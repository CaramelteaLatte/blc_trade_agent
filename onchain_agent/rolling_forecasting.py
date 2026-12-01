"""On-demand, fresh one-hour inference; kept separate from hourly experiments."""

import json
import os
import time
from pathlib import Path

from .data_tools import ROOT, DataError, sha256
from .forecasting import MODEL_ROOT, artifact_refs, fact, load_bundle, load_plan, predict_rows
from .forecast_models import threshold_bps
from .online_forecasting import (ONLINE_ROOT, forecast_result, load_record, online_status,
                                 record_paths, reference, rows_from_logs, score_due,
                                 unavailable, workflow_lock)
from .progress import safe_message
from .research import epoch, utc
from .rpc import block_header
from .stream_data import WindowCollector, canonical

ROLLING_ROOT = ONLINE_ROOT / "rolling"
POLICY = ROOT / "research/rolling_policy.json"


def rolling_result(record, path, *, existing=False):
    result = forecast_result(record, path, existing=existing)
    for key in ("forecast_mode", "requested_at_utc", "collection_period_utc", "input_anchor",
                "validation_scope", "market_context", "signal_basis"):
        result[key] = record[key]
    result["research_signal"] = record["prediction"]["research_signal"]
    refs = result["source_refs"]
    prefix = "online:" + record["id"]
    for key, unit in (("recent_volatility_bps", "bps"), ("recent_return_bps", "bps"),
                      ("recent_volume_usdc", "USDC"), ("recent_swap_count", "events"),
                      ("signed_flow_ratio", "ratio"), ("large_volume_share", "ratio")):
        result["facts"].append(fact(prefix, "context/" + key, record["market_context"][key], unit, refs))
    # Explicit percent facts keep user-facing conversions evidence-backed.
    for key, value in record["prediction"].items():
        if key.endswith("_bps"):
            result["facts"].append(fact(prefix, key[:-4] + "_percent", value / 100, "percent", refs))
    return result


def snapshot_details(manifest, snapshot):
    refs = [reference(snapshot / name, "rolling-input:" + manifest["id"] + ":" + name)
            for name in ("events.ndjson", "manifest.json")]
    return {"collection_period_utc": manifest.get("period_utc"), "input_anchor": manifest["anchor"],
            "input_quality": {"collection_complete": manifest["collection_complete"],
                              "finality": manifest["finality"], "independent_verification": False,
                              "requested_blocks": manifest.get("requested_blocks"),
                              "logs": manifest.get("logs"), "rpc_requests": manifest.get("rpc_requests"),
                              "cache_hits": manifest.get("cache_hits")},
            "source_refs": refs, "snapshot": str(snapshot)}


def issue_rolling(*, folder=None, root=ROLLING_ROOT, collector=None, clock=time.time, progress=None):
    """Publish at any wall-clock time, after freshness and complete-input gates."""
    root = Path(root)
    emit = progress or (lambda _: None)
    requested = int(clock())
    details = {"forecast_mode": "rolling", "requested_at_utc": utc(requested)}
    owns_collector = collector is None
    try:
        with workflow_lock(root):
            folder = Path(folder or MODEL_ROOT / load_plan()["version"]).resolve()
            bundle, _ = load_bundle(folder)
            policy = json.loads(POLICY.read_text())
            collector = collector or WindowCollector(progress=emit)
            for attempt in range(policy["maximum_collection_passes"]):
                emit("读取最新链头，准备随后 60 分钟的滚动预测输入…")
                head = block_header(collector.rpc, policy["input_finality"])
                now = int(clock())
                if not 0 <= now - head["timestamp"] <= policy["maximum_latest_head_age_seconds"]:
                    raise DataError("Latest chain head is stale or ahead of the local clock.")
                as_of = head["timestamp"]
                if as_of < epoch(bundle["plan"]["calibration_end_utc"]) or now < epoch(bundle["frozen_at_utc"]):
                    raise DataError("Frozen model did not exist or was not calibrated before this prediction time.")
                identity = "rolling-" + utc(as_of).replace(":", "").replace("+0000", "Z") + "-" + sha256(folder / "bundle.json")[:12]
                path, checksum = record_paths(root, identity)
                if path.exists():
                    record = load_record(path)
                    anchor = record["input_anchor"]
                    if block_header(collector.rpc, anchor["number"])["hash"] != anchor["hash"]:
                        raise DataError("Existing rolling forecast input anchor reorganized; refusing reuse.")
                    if not 0 <= int(clock()) - as_of <= policy["maximum_input_age_seconds"]:
                        continue
                    return rolling_result(record, path, existing=True)

                start = as_of - policy["input_hours_with_warmup"] * 3600
                logs, manifest, snapshot = collector.collect_window(start, as_of, policy["input_finality"])
                details.update(snapshot_details(manifest, snapshot))
                if manifest["collection_complete"] is not True:
                    raise DataError("Incomplete input snapshot; no rolling forecast.")
                if manifest["finality"] != policy["input_finality"]:
                    raise DataError("Input finality differs from the rolling policy.")
                expected_period = {"start_inclusive": utc(start), "end_exclusive": utc(as_of)}
                if manifest.get("period_utc") != expected_period:
                    raise DataError("Input snapshot period does not match the requested rolling window.")
                age = int(clock()) - as_of
                if age < 0:
                    raise DataError("Input cutoff is ahead of the local clock.")
                if age > policy["maximum_input_age_seconds"]:
                    emit("初次采集期间输入已变旧，复用缓存补齐最新区块后再预测…")
                    continue
                rows, hours = rows_from_logs(logs, bundle["plan"], start, as_of)
                row = rows[-1]
                if row["decision_time"] != as_of or row["input_issue"]:
                    raise DataError("Rolling model input rejected: " + str(row["input_issue"]))
                prediction = predict_rows(bundle, [row])[0]
                prediction.pop("return_actual_bps")
                prediction.pop("volatility_actual_bps")
                issued = int(clock())
                if not 0 <= issued - as_of <= policy["maximum_input_age_seconds"]:
                    emit("推理后再次检查输入新鲜度；补齐当前窗口…")
                    continue
                recent = hours[-1]
                signal_basis = {
                    "rule": "buy if return interval lower bound exceeds assumed cost threshold; sell if upper bound is below its negative; otherwise observe",
                    "volatility_does_not_determine_direction": True,
                    "interval_validation": "Calibrated on UTC-hourly samples; rolling-window coverage has not been independently evaluated."}
                quality = {**details["input_quality"], "model_window_passed": True,
                           "input_age_seconds_at_issue": issued - as_of,
                           "price_age_seconds": row["price_age_seconds"], "collection_passes": attempt + 1}
                record = {"id": identity, "forecast_mode": "rolling", "requested_at_utc": utc(requested),
                          "as_of_utc": utc(as_of), "issued_at_utc": utc(issued),
                          "target_period_utc": {"start_inclusive": utc(as_of), "end_exclusive": utc(as_of + 3600)},
                          "input_period_utc": {"start_inclusive": utc(as_of - 86400), "end_exclusive": utc(as_of)},
                          "collection_period_utc": expected_period, "publication_delay_seconds": issued - as_of,
                          "prediction": prediction, "policy": policy,
                          "evidence_mode": "simulated_rpc" if getattr(collector, "simulated", False) else "live_rpc",
                          "model_version": bundle["version"], "model_folder": str(folder),
                          "model_bundle_sha256": sha256(folder / "bundle.json"),
                          "model_refs": artifact_refs(folder) + [reference(POLICY, "rolling-policy:" + policy["version"])],
                          "selected_models": {target: data["selected_id"] for target, data in bundle["targets"].items()},
                          "trade_assumptions": bundle["plan"]["trade_assumptions"],
                          "signal_threshold_bps": threshold_bps(bundle["plan"]),
                          "input_refs": details["source_refs"], "input_anchor": manifest["anchor"],
                          "input_quality": quality, "signal_basis": signal_basis,
                          "market_context": {"period_utc": {"start_inclusive": utc(as_of - 3600), "end_exclusive": utc(as_of)},
                                             "recent_volatility_bps": recent["current_rv_bps"], "recent_return_bps": recent["return_bps"],
                                             "recent_volume_usdc": recent["usdc_volume"], "recent_swap_count": recent["swap_count"],
                                             "signed_flow_ratio": recent["signed_imbalance"], "large_volume_share": recent["large_volume_share"]},
                          "validation_scope": {"model_training_alignment": "UTC-hourly", "inference_alignment": "latest-chain timestamp",
                                               "rolling_holdout_evaluated": False, "interval_coverage_guaranteed": False},
                          "source_sha256": {name: sha256(ROOT / "onchain_agent" / name) for name in
                                            ("rolling_forecasting.py", "online_forecasting.py", "stream_data.py", "stream_rpc.py")},
                          "limitations": ["Experimental rolling inference using a frozen UTC-hourly model; no independent rolling-window holdout or coverage validation.",
                                          "Intervals reuse hourly calibration residuals; they are reference ranges, not per-instance confidence probabilities.",
                                          "Target is the 60 minutes after the latest input cutoff, not after the final LLM response; publication delay is explicitly recorded.",
                                          "Input excludes all events at or after the cutoff. Latest blocks remain provisional and rely on one RPC provider.",
                                          "Research signals use historical cost assumptions; no orders or verified live profitability."]}
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    stream.write(canonical(record) + b"\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                checksum.write_text(sha256(path) + "\n")
                emit("滚动预测已保存：未来 60 分钟的估计、参考区间与研究信号已生成。")
                return rolling_result(record, path)
            raise DataError("Input remained stale after bounded refresh attempts; retry after the cache has warmed.")
    except Exception as exc:
        return unavailable(root, "unavailable", safe_message(str(exc)), int(clock()),
                           error_type=type(exc).__name__, **details)
    finally:
        if owns_collector and collector is not None and hasattr(collector.rpc, "close"):
            collector.rpc.close()


def rolling_status(*, root=ROLLING_ROOT, limit=24):
    result = online_status(root=root, limit=limit)
    result["forecast_mode"] = "rolling"
    result["limitations"].append("Rolling records are separate from the UTC-hourly experiment; hourly holdout scores do not validate this inference mode.")
    return result


def score_rolling(*, root=ROLLING_ROOT, **kwargs):
    return score_due(root=root, **kwargs)
