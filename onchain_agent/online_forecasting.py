"""Publish immutable, timely forecasts and score their finalized outcomes later."""

import fcntl
import json
import os
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .data_tools import ROOT, DataError, sha256
from .forecast_features import augment_hours, build_rows
from .forecasting import MODEL_ROOT, load_plan, load_bundle, predict_rows, fact, artifact_refs
from .forecast_models import threshold_bps
from .research import decode_swap, epoch, hourly_features, utc
from .raw_data import SWAP
from .rpc import block_header
from .stream_data import WindowCollector, atomic_json, digest

ONLINE_ROOT = ROOT / "reports/online_forecasts"
POLICY = ROOT / "research/live_policy.json"


@contextmanager
def workflow_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".workflow.lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DataError("Another live forecast/scoring job is running; retry later.") from None
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def rows_from_logs(logs, plan, start, end):
    swaps = [decode_swap(log) for log in logs if log["topics"][0] == SWAP]
    swaps.sort(key=lambda s: (s["block"], s["tx_index"], s["log_index"]))
    adapted = {**plan, "start_utc": utc(start), "end_utc_exclusive": utc(end)}
    hours, grid = hourly_features(swaps, adapted)
    augment_hours(hours, swaps)
    return build_rows(hours, grid, plan), hours


def reference(path, prefix):
    path = Path(path).resolve()
    return {"id": prefix, "file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path), "sha256": sha256(path)}


def record_paths(root, identity):
    return root / "issued" / f"{identity}.json", root / "issued" / f"{identity}.sha256"


def load_record(path):
    expected = path.with_suffix(".sha256").read_text().strip()
    if sha256(path) != expected:
        raise DataError("Published forecast record changed; refusing to score or report it.")
    record = json.loads(path.read_text())
    for source in record["input_refs"]:
        location = Path(source["file"])
        location = location if location.is_absolute() else ROOT / location
        if sha256(location) != source["sha256"]:
            raise DataError("Published forecast input snapshot changed.")
    return record


def forecast_result(record, path, *, existing=False):
    refs = record["input_refs"] + record["model_refs"] + [reference(path, "online-issued:" + record["id"])]
    prefix = "online:" + record["id"]
    facts = [fact(prefix, k, v, "bps", refs) for k, v in record["prediction"].items() if k.endswith("_bps")]
    facts += [fact(prefix, "publication_delay_seconds", record["publication_delay_seconds"], "seconds", refs),
              fact(prefix, "signal_threshold_bps", record["signal_threshold_bps"], "bps", refs)]
    return {"status": "ok", "data_mode": "prospective_forecast", "forecast_complete": True,
            "record_id": record["id"], "evidence_mode": record["evidence_mode"], "existing_record": existing,
            "as_of_utc": record["as_of_utc"], "issued_at_utc": record["issued_at_utc"],
            "target_period_utc": record["target_period_utc"], "input_period_utc": record["input_period_utc"],
            "publication_delay_seconds": record["publication_delay_seconds"], "model_version": record["model_version"],
            "selected_models": record["selected_models"], "prediction": record["prediction"],
            "trade_assumptions": record["trade_assumptions"], "input_quality": record["input_quality"],
            "limitations": record["limitations"], "facts": facts, "source_refs": refs}


def issue_live(*, folder=None, root=ONLINE_ROOT, collector=None, clock=time.time, progress=None):
    root = Path(root)
    with workflow_lock(root):
        return _issue_live(folder, root, collector, clock, progress)


def _issue_live(folder, root, collector, clock, progress):
    emit = progress or (lambda _: None)
    now = int(clock())
    as_of = now // 3600 * 3600
    folder = Path(folder or MODEL_ROOT / load_plan()["version"]).resolve()
    policy = json.loads(POLICY.read_text())
    owns_collector = collector is None
    identity = utc(as_of).replace(":", "").replace("+0000", "Z") + "-" + sha256(folder / "bundle.json")[:12] if (folder / "bundle.json").exists() else "untrained"
    path, checksum = record_paths(root, identity)
    try:
        bundle, _ = load_bundle(folder)
        if path.exists():
            return forecast_result(load_record(path), path, existing=True)
        if as_of < epoch(bundle["plan"]["calibration_end_utc"]) or now < epoch(bundle["frozen_at_utc"]):
            raise DataError("Frozen model did not exist or was not calibrated before this prediction time.")
        collector = collector or WindowCollector(progress=emit)
        start = as_of - policy["input_hours_with_warmup"] * 3600
        # Even outside the issuance window, warm/resume caches for the next hour.
        logs, manifest, snapshot = collector.collect_window(start, as_of, policy["input_finality"])
        if not manifest["collection_complete"]:
            raise DataError("Incomplete input snapshot; no forecast.")
        now = int(clock())
        delay = now - as_of
        if delay < 0 or not 0 <= now - manifest["anchor"]["timestamp"] <= policy["maximum_latest_head_age_seconds"]:
            # Check the latest head again: an initial anchor can age during collection.
            head = block_header(collector.rpc, "latest")
            if not 0 <= now - head["timestamp"] <= policy["maximum_latest_head_age_seconds"]:
                raise DataError("Latest chain head is stale or ahead of the local clock.")
        if not 0 <= delay <= policy["maximum_publication_delay_seconds"]:
            return unavailable(root, "waiting_for_boundary", "Input cache warmed; the five-minute publication window was missed. No forecast issued.",
                               now, next_as_of=utc((now // 3600 + 1) * 3600), snapshot=str(snapshot))
        emit("输入采集完成，复用冻结特征与模型；检查发布时间…")
        rows, _ = rows_from_logs(logs, bundle["plan"], start, as_of)
        row = rows[-1]
        if row["decision_time"] != as_of or row["input_issue"]:
            raise DataError("Live model input rejected: " + str(row["input_issue"]))
        prediction = predict_rows(bundle, [row])[0]
        prediction.pop("return_actual_bps")
        prediction.pop("volatility_actual_bps")
        issued = int(clock())
        if not 0 <= issued - as_of <= policy["maximum_publication_delay_seconds"]:
            return unavailable(root, "waiting_for_boundary", "Publication deadline passed during inference; no forecast issued.", issued)
        refs = [reference(snapshot / name, "online-input:" + manifest["id"] + ":" + name) for name in ("events.ndjson", "manifest.json")]
        record = {"id": identity, "as_of_utc": utc(as_of), "issued_at_utc": utc(issued),
                  "target_period_utc": {"start_inclusive": utc(as_of), "end_exclusive": utc(as_of + 3600)},
                  "input_period_utc": {"start_inclusive": utc(as_of - 86400), "end_exclusive": utc(as_of)},
                  "publication_delay_seconds": issued - as_of, "prediction": prediction,
                  "evidence_mode": "simulated_rpc" if getattr(collector, "simulated", False) else "live_rpc",
                  "policy": policy, "model_version": bundle["version"], "model_folder": str(folder),
                  "model_bundle_sha256": sha256(folder / "bundle.json"), "model_refs": artifact_refs(folder),
                  "selected_models": {t: d["selected_id"] for t, d in bundle["targets"].items()},
                  "trade_assumptions": bundle["plan"]["trade_assumptions"], "signal_threshold_bps": threshold_bps(bundle["plan"]),
                  "input_refs": refs, "input_anchor": manifest["anchor"],
                  "input_quality": {"collection_complete": True, "model_window_passed": True, "price_age_seconds": row["price_age_seconds"],
                                    "finality": policy["input_finality"], "rpc_requests": manifest.get("rpc_requests"),
                                    "cache_hits": manifest.get("cache_hits"), "independent_verification": False},
                  "source_sha256": {"online_forecasting.py": sha256(Path(__file__)), "stream_data.py": sha256(ROOT / "onchain_agent/stream_data.py"),
                                    "live_policy.json": sha256(POLICY)},
                  "limitations": ["Prospective research record, not an executed trade or validated current-market advice.",
                                   "Target starts at as_of; publication is delayed, explicitly timestamped, and precedes target end. Input excludes all target-hour events.",
                                   "Latest-chain inputs are provisional; scoring checks their anchor again. One RPC provider, not independent verification.",
                                   "Historical nominal 90% intervals under-covered in November. No live coverage or profitability guarantee.",
                                   "Trading costs are historical research assumptions; no live execution or PnL is simulated."]}
        path.parent.mkdir(parents=True, exist_ok=True)
        # Only one publisher holds the workflow lock; never overwrite an issued record.
        with path.open("xb") as stream:
            from .stream_data import canonical
            stream.write(canonical(record) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        checksum.write_text(sha256(path) + "\n")
        emit("预测已保存；真实目标尚未结束，等待最终确认后评分。")
        return forecast_result(record, path)
    except (ValueError, OSError, KeyError, TypeError, ImportError) as exc:
        return unavailable(root, "unavailable", str(exc), int(clock()))
    finally:
        if owns_collector and collector is not None and hasattr(collector.rpc, "close"):
            collector.rpc.close()


def unavailable(root, status, reason, now, **details):
    result = {"status": status, "data_mode": "prospective_forecast", "forecast_complete": False,
              "research_signal": "unavailable", "reason": reason, "checked_at_utc": utc(now),
              "facts": [], "source_refs": [], **details}
    identifier = datetime.fromtimestamp(now, timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    atomic_json(root / "attempts" / (identifier + ".json"), result)
    return result


def score_due(*, root=ONLINE_ROOT, collector=None, clock=time.time, progress=None, limit=24):
    """Labels are fetched only after target end; frozen predictions are never revised."""
    root = Path(root)
    if type(limit) is not int or not 1 <= limit <= 168:
        raise DataError("Scoring limit must be 1–168.")
    with workflow_lock(root):
        results = []
        for path in sorted((root / "issued").glob("*.json")):
            if len(results) >= limit:
                break
            target = root / "scores" / path.name
            active = None
            try:
                record = load_record(path)
                if target.exists():
                    continue
                end = epoch(record["target_period_utc"]["end_exclusive"])
                if int(clock()) < end:
                    results.append({"id": record["id"], "status": "pending", "reason": "Target has not ended; no outcome requested."})
                    continue
                if not epoch(record["as_of_utc"]) <= epoch(record["issued_at_utc"]) < end:
                    raise DataError("Forecast was not published before outcome end.")
                bundle, _ = load_bundle(Path(record["model_folder"]))
                if sha256(Path(record["model_folder"]) / "bundle.json") != record["model_bundle_sha256"]:
                    raise DataError("Model bundle differs from the published forecast.")
                active = collector or WindowCollector(progress=progress)
                anchor = record["input_anchor"]
                if block_header(active.rpc, anchor["number"])["hash"] != anchor["hash"]:
                    outcome = {"id": record["id"], "status": "invalidated_reorg", "reason": "Original input anchor is no longer canonical; no numerical score."}
                else:
                    start = end - 7200  # one prior hour supplies the initial grid quote
                    logs, manifest, snapshot = active.collect_window(start, end, "finalized")
                    if not manifest["collection_complete"] or manifest["finality"] != "finalized":
                        raise DataError("Outcome collection is not complete and finalized.")
                    if block_header(active.rpc, anchor["number"])["hash"] != anchor["hash"]:
                        raise DataError("Input chain reorganized during scoring; retry and invalidate if necessary.")
                    _, hours = rows_from_logs(logs, bundle["plan"], start, end)
                    last = hours[-1]
                    actual = {"volatility": last["current_rv_bps"], "return": last["return_bps"]}
                    if any(v is None for v in actual.values()):
                        raise DataError("Outcome price grid is missing or stale; no score.")
                    values = {}
                    for name, value in actual.items():
                        p = record["prediction"]
                        values[name] = {"actual_bps": value, "prediction_bps": p[name + "_prediction_bps"],
                                        "absolute_error_bps": abs(value - p[name + "_prediction_bps"]),
                                        "interval_covered": p[name + "_lower_bps"] <= value <= p[name + "_upper_bps"]}
                    outcome = {"id": record["id"], "status": "scored", "scores": values,
                               "evidence_mode": record["evidence_mode"], "scored_at_utc": utc(int(clock())),
                               "issued_record_sha256": sha256(path), "finality": "finalized",
                               "outcome_refs": [reference(snapshot / name, "online-outcome:" + manifest["id"] + ":" + name) for name in ("events.ndjson", "manifest.json")]}
                atomic_json(target, outcome)
                target.with_suffix(".sha256").write_text(sha256(target) + "\n")
                results.append(outcome)
            except (ValueError, OSError, KeyError, TypeError, ImportError) as exc:
                results.append({"id": path.stem, "status": "unavailable", "reason": str(exc)})
            finally:
                if collector is None and active is not None and hasattr(active.rpc, "close"):
                    active.rpc.close()
        response = {"status": "ok", "checked_at_utc": utc(int(clock())), "results": results,
                    "scope": "Due forecasts only; not-yet-finalized or failed outcomes remain retryable. No refitting or live PnL."}
        atomic_json(root / "last_scoring_attempt.json", response)
        return response


def online_status(*, root=ONLINE_ROOT, limit=24):
    """Read recorded forecasts and scores without RPC or fitting; simulations separated."""
    if type(limit) is not int or not 1 <= limit <= 168:
        raise DataError("Status limit must be 1–168.")
    root = Path(root)
    items, refs, issues = [], [], []
    for path in sorted((root / "issued").glob("*.json"), reverse=True)[:limit]:
        try:
            record = load_record(path)
            item = {key: record[key] for key in ("id", "as_of_utc", "issued_at_utc", "target_period_utc", "evidence_mode", "prediction", "publication_delay_seconds")}
            refs.append(reference(path, "online-issued:" + record["id"]))
            score_path = root / "scores" / path.name
            if score_path.exists():
                if sha256(score_path) != score_path.with_suffix(".sha256").read_text().strip():
                    raise DataError("Saved outcome score changed.")
                score = json.loads(score_path.read_text())
                for ref in score.get("outcome_refs", []):
                    location = Path(ref["file"])
                    if sha256(location if location.is_absolute() else ROOT / location) != ref["sha256"]:
                        raise DataError("Saved outcome evidence changed.")
                item["outcome"] = score
                refs.append(reference(score_path, "online-score:" + record["id"]))
            else:
                item["outcome"] = {"status": "pending"}
            items.append(item)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            issues.append({"id": path.stem, "reason": str(exc)})
    snapshot_payload = {"records_limit": limit, "records": items, "issues": issues}
    snapshot_id = digest(snapshot_payload)
    snapshot_path = root / "status_snapshots" / (snapshot_id + ".json")
    if not snapshot_path.exists():
        atomic_json(snapshot_path, snapshot_payload)
    elif json.loads(snapshot_path.read_text()) != snapshot_payload:
        raise DataError("Status evidence snapshot changed.")
    refs.append(reference(snapshot_path, "online-status-snapshot:" + snapshot_id))
    groups = {}
    facts = []
    # Prefix includes this exact list of evidence; different bounded queries do not conflict.
    prefix = "online-status:" + digest(refs)[:16]
    for mode in ("live_rpc", "simulated_rpc"):
        selected = [r for r in items if r["evidence_mode"] == mode]
        scored = [r["outcome"] for r in selected if r["outcome"]["status"] == "scored"]
        group = {"issued": len(selected), "scored": len(scored),
                 "pending": sum(r["outcome"]["status"] == "pending" for r in selected),
                 "invalidated_reorg": sum(r["outcome"]["status"] == "invalidated_reorg" for r in selected)}
        for key, value in group.items():
            facts.append(fact(prefix, mode + "/" + key, value, "forecasts", refs))
        if scored:
            group["targets"] = {}
            for name in ("volatility", "return"):
                mae = sum(s["scores"][name]["absolute_error_bps"] for s in scored) / len(scored)
                coverage = sum(s["scores"][name]["interval_covered"] for s in scored) / len(scored)
                group["targets"][name] = {"mae_bps": mae, "interval_coverage": coverage}
                facts.extend([fact(prefix, mode + "/" + name + "/mae", mae, "bps", refs),
                              fact(prefix, mode + "/" + name + "/coverage", coverage, "ratio", refs)])
        groups[mode] = group
    attempts = sorted((root / "attempts").glob("*.json"), reverse=True)
    last_attempt = json.loads(attempts[0].read_text()) if attempts else None
    return {"status": "unavailable" if issues else "ok", "data_mode": "online_evaluation", "study_complete": not issues,
            "records_limit": limit, "records": items, "summary": groups, "issues": issues,
            "latest_unsuccessful_attempt": last_attempt, "facts": facts if not issues and refs else [], "source_refs": refs,
            "limitations": ["Bounded recent records, not the entire forecasting history. Pending is not zero error.",
                            "Simulated and actual RPC records are separated. Very few prospective scores cannot establish reliable coverage or trading value."]}


def watch(*, minutes=75, poll_seconds=30, stop_after_scores=0, progress=None):
    """Bounded foreground scheduler, interruptible by Ctrl-C; no daemon installation."""
    if not 1 <= minutes <= 1440 or not 10 <= poll_seconds <= 300 or not 0 <= stop_after_scores <= 168:
        raise DataError("Use 1–1440 minutes and 10–300 seconds per polling interval.")
    with workflow_lock(ONLINE_ROOT / "monitor"):
        job = {"status": "running", "pid": os.getpid(), "started_at_utc": utc(int(time.time())),
               "maximum_minutes": minutes, "poll_seconds": poll_seconds, "stop_after_real_scores": stop_after_scores}
        atomic_json(ONLINE_ROOT / "monitor/run.json", job)
        try:
            result = _watch(minutes, poll_seconds, stop_after_scores, progress)
            job["status"] = "finished"
            return result
        except KeyboardInterrupt:
            job["status"] = "interrupted"
            raise
        except Exception:
            job["status"] = "failed"
            raise
        finally:
            job["ended_at_utc"] = utc(int(time.time()))
            atomic_json(ONLINE_ROOT / "monitor/run.json", job)


def _watch(minutes, poll_seconds, stop_after_scores, progress):
    emit = progress or print
    deadline = time.monotonic() + minutes * 60
    first, published_hour, last_attempt, last_score = True, None, 0, 0
    while time.monotonic() < deadline:
        now = int(time.time())
        hour = now // 3600 * 3600
        if first or (now - hour <= 300 and published_hour != hour and now - last_attempt >= 60):
            result = issue_live(progress=emit)
            emit("发布状态：" + result["status"])
            if result["status"] == "ok":
                published_hour = hour
            first, last_attempt = False, int(time.time())
        if time.time() - last_score >= 60:
            scored = score_due(progress=emit)
            emit("到期检查：" + ", ".join(r["status"] for r in scored["results"]) if scored["results"] else "等待下一整点或预测到期…")
            last_score = time.time()
            if stop_after_scores and online_status(limit=168)["summary"]["live_rpc"]["scored"] >= stop_after_scores:
                emit("已达到真实前瞻评分数量，结束本次监测。")
                break
        time.sleep(min(poll_seconds, max(0, deadline - time.monotonic())))
    return online_status()
