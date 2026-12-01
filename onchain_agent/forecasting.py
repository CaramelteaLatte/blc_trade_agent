"""Train/calibrate once, freeze, then evaluate a chronologically held-out block."""

import hashlib
import json
import math
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path

import numpy as np

from .data_tools import ROOT, POOL, Dataset, DataError, sha256
from .forecast_features import dataset_rows, partition
from .forecast_models import backtest, fit_target, interval, predict, scores, signal, threshold_bps
from .research import epoch, utc, write_csv

PLAN = ROOT / "research/forecast_plan.json"
MODEL_ROOT = ROOT / "reports/forecasting"
CORE = ["forecast_features.py", "forecast_models.py", "forecasting.py", "research.py", "raw_data.py", "data_tools.py", "data_quality.py"]
LIMITATIONS = [
    "Historical replay from one USDC/WETH pool; not a live forecast or an executed trade.",
    "Local raw/status consistency checked; chain origin and completeness not independently verified.",
    "Nominal 90% residual-calibrated intervals are not a per-forecast probability or a guarantee under serial dependence/regime change.",
    "Active liquidity can change on tick crossings; it is not total pool TVL or identified LP capital withdrawal.",
    "Returns are pool WETH/USDC log returns. Trading costs and delayed spot execution are assumptions, not verified fills.",
]


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def load_plan(path=PLAN):
    plan = json.loads(Path(path).read_text())
    times = [epoch(plan[k]) for k in ["start_utc", "train_end_utc", "validation_end_utc", "calibration_end_utc", "test_end_utc"]]
    if times != sorted(set(times)) or any(t % 86400 for t in times):
        raise DataError("Forecast partitions must be strictly ordered UTC midnights.")
    if (plan["pool"] != POOL or plan["lookback_hours"] != 24 or plan["target_seconds"] != 3600
            or plan["price_grid_seconds"] != 300 or plan["large_swap_usdc"] != 100000
            or plan["trade_assumptions"]["entry_delay_seconds"] != 300 or not 0 < plan["alpha"] < 1):
        raise DataError("Unsupported forecast plan settings.")
    return plan


def source_hashes():
    return {"onchain_agent/" + name: sha256(ROOT / "onchain_agent" / name) for name in CORE}


def train(plan_path=PLAN, output=None, data_dir=None, progress=None):
    emit = progress or (lambda _: None)
    plan = load_plan(plan_path)
    folder = Path(output or MODEL_ROOT / plan["version"])
    if folder.exists():
        bundle, manifest = load_bundle(folder)
        if bundle["plan"] != plan:
            raise DataError("Existing version has a different plan; never overwrite a frozen experiment.")
        return folder
    folder.parent.mkdir(parents=True, exist_ok=True)
    hashes = source_hashes()
    emit("仅载入训练、验证和校准数据（截至 11 月 1 日前），不读取 11 月测试结果…")
    rows, refs = dataset_rows(plan, plan["start_utc"], plan["calibration_end_utc"], data_dir)
    boundaries = [("train", plan["start_utc"], plan["train_end_utc"]),
                  ("validation", plan["train_end_utc"], plan["validation_end_utc"]),
                  ("calibration", plan["validation_end_utc"], plan["calibration_end_utc"])]
    parts, exclusions = {}, {}
    for phase, first, last in boundaries:
        parts[phase], exclusions[phase] = partition(rows, first, last)
        if len(parts[phase]) < plan["minimum_samples"][phase]:
            raise DataError(f"Too few eligible {phase} hours: {len(parts[phase])}.")
    targets = {}
    for target in ("volatility", "return"):
        emit("正在拟合并验证：" + ("未来一小时波动率" if target == "volatility" else "未来一小时收益"))
        targets[target] = fit_target(parts["train"], parts["validation"], parts["calibration"], target, plan)
    if hashes != source_hashes():
        raise DataError("Forecast source code changed during fitting; discard this run.")
    bundle = {"version": plan["version"], "plan": plan, "targets": targets,
              "training_counts": {k: len(v) for k, v in parts.items()}, "exclusions": exclusions,
              "frozen_at_utc": datetime.now(timezone.utc).isoformat(), "test_scores_seen": False,
              "libraries": {name: version(name) for name in ["numpy", "scikit-learn", "scipy"]},
              "source_refs": refs, "limitations": LIMITATIONS}
    with tempfile.TemporaryDirectory(prefix=".forecast-", dir=folder.parent) as temporary:
        stage = Path(temporary)
        save(stage / "bundle.json", bundle)
        save(stage / "plan.json", plan)
        table = [{"target": target, "candidate": name, **score}
                 for target, result in targets.items() for name, score in result["validation_scores"].items()]
        # Different targets have different directional score fields.
        for row in table:
            row.setdefault("direction_decision_fraction", None)
            row.setdefault("direction_accuracy_when_nonzero", None)
        write_csv(stage / "validation_scores.csv", table)
        save(stage / "manifest.json", {"source_sha256": hashes, "source_refs": refs,
             "artifact_sha256": {name: sha256(stage / name) for name in ["bundle.json", "plan.json", "validation_scores.csv"]}})
        stage.rename(folder)
    emit("模型及预测区间已冻结；测试结果尚未查看。")
    return folder


def load_bundle(folder=None):
    folder = Path(folder or MODEL_ROOT / load_plan()["version"])
    if not (folder / "manifest.json").is_file():
        raise DataError("No frozen model. Run train-forecast before querying predictions.")
    manifest = json.loads((folder / "manifest.json").read_text())
    for name, digest in manifest["artifact_sha256"].items():
        if Path(name).name != name or sha256(folder / name) != digest:
            raise DataError("Frozen forecast artifact changed; refusing to load it.")
    if manifest["source_sha256"] != source_hashes():
        raise DataError("Forecast core code differs from the frozen model. Use the recorded version; do not silently refit after opening the holdout.")
    return json.loads((folder / "bundle.json").read_text()), manifest


def predict_rows(bundle, rows):
    results = [{"decision_utc": r["decision_utc"], "label_end_utc": r["label_end_utc"]} for r in rows]
    for target, data in bundle["targets"].items():
        model = data["models"][data["selected_id"]]
        predictions = predict(model, rows)
        lo, hi = interval(model, predictions)
        for result, row, point, lower, upper in zip(results, rows, predictions, lo, hi):
            result.update({target + "_prediction_bps": float(point), target + "_lower_bps": float(lower),
                           target + "_upper_bps": float(upper), target + "_actual_bps": row["targets"][target]})
    for result in results:
        result["research_signal"] = signal(result["return_lower_bps"], result["return_upper_bps"], bundle["plan"])
    return results


def evaluate(folder=None, data_dir=None, progress=None):
    emit = progress or (lambda _: None)
    folder = Path(folder or MODEL_ROOT / load_plan()["version"])
    bundle, manifest = load_bundle(folder)
    output = folder / "evaluation"
    if (output / "manifest.json").exists():
        verify_evaluation(output)
        return json.loads((output / "summary.json").read_text()), output
    plan = bundle["plan"]
    marker = folder / "holdout_opened.json"
    if not marker.exists():
        with marker.open("x") as stream:
            json.dump({"opened_at_utc": datetime.now(timezone.utc).isoformat(), "frozen_bundle_sha256": sha256(folder / "bundle.json"),
                       "test_start": plan["calibration_end_utc"], "test_end_exclusive": plan["test_end_utc"]}, stream, indent=2)
    emit("冻结模型已核对；开始一次保留测试，不调整参数或交易阈值…")
    start = utc(epoch(plan["calibration_end_utc"]) - 2 * 86400)
    all_rows, refs = dataset_rows(plan, start, plan["test_end_utc"], data_dir)
    rows, exclusions = partition(all_rows, plan["calibration_end_utc"], plan["test_end_utc"])
    if len(rows) < plan["minimum_samples"]["test"]:
        raise DataError("Too few eligible test hours.")
    target_scores = {}
    for target, target_data in bundle["targets"].items():
        actual = np.asarray([r["targets"][target] for r in rows])
        results = {}
        for name, model in target_data["models"].items():
            prediction = predict(model, rows)
            lo, hi = interval(model, prediction)
            results[name] = {**scores(actual, prediction, target),
                             "interval_coverage": float(np.mean((actual >= lo) & (actual <= hi))),
                             "mean_interval_width_bps": float(np.mean(hi - lo))}
        target_scores[target] = {"selected_id": target_data["selected_id"], "group_winners": target_data["group_winners"], "scores": results}
    predictions = predict_rows(bundle, rows)
    strategy = backtest(rows, predictions, plan)
    summary = {"status": "ok", "study_complete": True, "version": bundle["version"],
               "test_period_utc": {"start_inclusive": plan["calibration_end_utc"], "end_exclusive": plan["test_end_utc"]},
               "nominal_test_hours": (epoch(plan["test_end_utc"]) - epoch(plan["calibration_end_utc"])) // 3600,
               "eligible_test_hours": len(rows), "exclusions": exclusions, "training_counts": bundle["training_counts"],
               "targets": target_scores, "signal_counts": dict(Counter(r["research_signal"] for r in predictions)),
               "strategy": {k: v for k, v in strategy.items() if k != "curve"},
               "trade_assumptions": plan["trade_assumptions"], "nominal_interval_coverage": 1 - plan["alpha"],
               "limitations": LIMITATIONS + ["A single 20-day test is not proof of stable profitability; no statistical significance is claimed for differences among these multiple comparisons."]}
    with tempfile.TemporaryDirectory(prefix=".evaluation-", dir=folder) as temporary:
        stage = Path(temporary)
        save(stage / "summary.json", summary)
        write_csv(stage / "predictions.csv", predictions)
        write_csv(stage / "strategy.csv", strategy["curve"])
        save(stage / "excluded_hours.json", [{"decision_utc": r["decision_utc"], "input_issue": r["input_issue"], "targets_available": all(v is not None for v in r["targets"].values())}
            for r in all_rows if epoch(plan["calibration_end_utc"]) <= r["decision_time"] < epoch(plan["test_end_utc"]) and r not in rows])
        save(stage / "manifest.json", {"frozen_bundle_sha256": sha256(folder / "bundle.json"), "source_refs": refs,
            "source_sha256": source_hashes(), "artifact_sha256": {name: sha256(stage / name) for name in
             ["summary.json", "predictions.csv", "strategy.csv", "excluded_hours.json"]}})
        stage.rename(output)
    return summary, output


def verify_evaluation(output):
    manifest = json.loads((output / "manifest.json").read_text())
    if manifest["frozen_bundle_sha256"] != sha256(output.parent / "bundle.json"):
        raise DataError("Test results do not match the frozen model.")
    for name, digest in manifest["artifact_sha256"].items():
        if Path(name).name != name or sha256(output / name) != digest:
            raise DataError("Forecast evaluation artifacts changed.")


def artifact_refs(folder, include_evaluation=False):
    paths = [folder / "bundle.json", folder / "manifest.json"]
    if include_evaluation:
        paths += [folder / "evaluation/summary.json", folder / "evaluation/manifest.json"]
    digest = sha256(folder / "bundle.json")[:16]
    refs = []
    for path in paths:
        relative = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        refs.append({"id": "forecast-model:" + digest + ":" + path.relative_to(folder).as_posix(),
                     "file": relative, "sha256": sha256(path)})
    return refs


def fact(prefix, key, value, unit, refs):
    return {"id": prefix + "/" + key, "metric": key,
            "value": format(value, ".8f") if isinstance(value, float) else str(value) if value is not None else None,
            "unit": unit, "evidence_ids": [ref["id"] for ref in refs]}


def forecast_at(as_of, folder=None, data_dir=None):
    """Input-only historical replay; neither future labels nor test scores are loaded."""
    folder = Path(folder or MODEL_ROOT / load_plan()["version"])
    bundle, _ = load_bundle(folder)
    plan = bundle["plan"]
    stamp = epoch(as_of)
    if stamp % 3600:
        raise DataError("Forecast as_of must be an explicit timezone-aware whole-hour timestamp.")
    if stamp < epoch(plan["calibration_end_utc"]):
        raise DataError("This model was calibrated later than the requested as_of; using it would leak future information.")
    start_stamp = stamp - 24 * 3600 - plan["maximum_price_age_seconds"]
    start = datetime.fromtimestamp(start_stamp, timezone.utc).date().isoformat()
    end_day = datetime.fromtimestamp(stamp, timezone.utc)
    end = (end_day.date() + timedelta(days=bool(stamp % 86400))).isoformat()
    try:
        rows, sources = dataset_rows(plan, start + "T00:00:00+00:00", end + "T00:00:00+00:00", data_dir, cutoff=stamp)
        row = rows[-1]
        if row["decision_time"] != stamp or row["input_issue"]:
            raise DataError("Model input window is unusable: " + str(row["input_issue"]))
    except DataError as exc:
        dataset = Dataset(data_dir)
        quality = dataset.failure_quality("get_period_metrics", {"start": start, "end": end}, exc)
        return {"status": "unavailable", "data_mode": "historical_forecast", "forecast_complete": False,
                "as_of_utc": utc(stamp), "reason": str(exc), "research_signal": "unavailable",
                "data_quality": quality, "facts": [], "source_refs": []}
    result = predict_rows(bundle, [row])[0]
    result.pop("volatility_actual_bps")
    result.pop("return_actual_bps")
    refs = sources + artifact_refs(folder)
    prefix = "forecast:" + sha256(folder / "bundle.json")[:16] + ":" + utc(stamp)
    facts = [fact(prefix, k, v, "bps", refs) for k, v in result.items() if k.endswith("_bps")]
    facts.append(fact(prefix, "nominal_coverage", 1 - plan["alpha"], "ratio", refs))
    facts.append(fact(prefix, "signal_threshold_bps", threshold_bps(plan), "bps", refs))
    facts.append(fact(prefix, "price_age_seconds", row["price_age_seconds"], "seconds", refs))
    return {"status": "ok", "data_mode": "historical_forecast", "forecast_complete": True, "pool": POOL,
            "as_of_utc": utc(stamp), "target_period_utc": {"start_inclusive": utc(stamp), "end_exclusive": utc(stamp + 3600)},
            "input_period_utc": {"start_inclusive": utc(stamp - 86400), "end_exclusive": utc(stamp)},
            "model_version": bundle["version"], "selected_models": {t: data["selected_id"] for t, data in bundle["targets"].items()},
            "prediction": result, "trade_assumptions": plan["trade_assumptions"],
            "input_quality": {"status": "passed_for_historical_replay", "price_age_seconds": row["price_age_seconds"], "lookback_hours": 24,
                              "independent_chain_verification": False},
            "facts": facts, "source_refs": refs, "limitations": LIMITATIONS}


def get_study(folder=None):
    folder = Path(folder or MODEL_ROOT / load_plan()["version"])
    load_bundle(folder)
    output = folder / "evaluation"
    if not (output / "manifest.json").is_file():
        raise DataError("Frozen model is not yet evaluated. Run evaluate-forecast explicitly; this tool never trains or opens a new holdout.")
    verify_evaluation(output)
    summary = json.loads((output / "summary.json").read_text())
    refs = artifact_refs(folder, True)
    prefix = "forecast-study:" + sha256(folder / "bundle.json")[:16]
    facts = [fact(prefix, k, summary[k], "hours", refs) for k in ("eligible_test_hours", "nominal_test_hours")]
    for target, data in summary["targets"].items():
        for name, score in data["scores"].items():
            for metric, value in score.items():
                unit = "bps" if metric.endswith("bps") else "hours" if metric == "samples" else "ratio"
                facts.append(fact(prefix, f"{target}/{name}/{metric}", value, unit, refs))
    for key in ["trades", "net_return_pct", "max_drawdown_at_trade_closes_pct", "buy_and_hold_net_return_pct", "cash_return_pct"]:
        facts.append(fact(prefix, "strategy/" + key, summary["strategy"][key], "trades" if key == "trades" else "percent", refs))
    for key, value in summary["signal_counts"].items():
        facts.append(fact(prefix, "signal/" + key, value, "hours", refs))
    return {**summary, "data_mode": "forecast_evaluation", "facts": facts, "source_refs": refs}
