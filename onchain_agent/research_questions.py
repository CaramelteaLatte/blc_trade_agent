"""Seven fixed descriptive/predictive research questions on the existing snapshots."""

import copy
import json
import math
import random
import statistics
import sys
import uuid
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path

from .data_tools import ROOT, DataError, sha256
from .research import (PLAN as BASE_PLAN, align_samples, epoch, fit_ols, group_stats,
                       hourly_features, load_plan, load_swaps, quantile,
                       write_csv, write_json)

PLAN = ROOT / "research/questions_plan.json"
FEATURE_UNITS = {"usdc_volume_numeric": "USDC", "absolute_flow_imbalance": "ratio",
                 "large_volume_share": "ratio"}


def load_questions(path=PLAN):
    config = json.loads(Path(path).read_text())
    questions = config["questions"]
    if (len(questions) != 3 or len({q["id"] for q in questions}) != 3
            or not 0 < config["signal_quantile"] < 1
            or not 0 < config["family_alpha"] < 1
            or config["minimum_test_group_hours"] < 1):
        raise DataError("Invalid research question plan.")
    for question in questions:
        if (question["feature"] not in FEATURE_UNITS
                or question["unit"] != FEATURE_UNITS[question["feature"]]
                or type(question["minimum_large_swaps"]) is not int
                or question["minimum_large_swaps"] < 0):
            raise DataError("Unsupported feature or signal rule.")
    return config


def usdc(raw):
    with localcontext() as context:
        context.prec = 50
        return format(Decimal(raw) / 10**6, "f")


def build_features(swaps, plan):
    hours, grid = hourly_features(swaps, plan)
    groups = [[] for _ in hours]
    start = epoch(plan["start_utc"])
    for swap in swaps:
        groups[(swap["timestamp"] - start) // 3600].append(swap)
    daily = {}
    for hour, group in zip(hours, groups):
        volume = sum(abs(s["amount0_raw"]) for s in group)
        large = sum(abs(s["amount0_raw"]) for s in group
                    if abs(s["amount0_raw"]) >= plan["large_swap_usdc"] * 10**6)
        buy = sum(s["amount0_raw"] for s in group if s["amount0_raw"] > 0 and s["amount1_raw"] < 0)
        sell = sum(-s["amount0_raw"] for s in group if s["amount0_raw"] < 0 and s["amount1_raw"] > 0)
        imbalance = (buy - sell) / (buy + sell) if buy + sell else None
        hour.update(large_usdc_volume=usdc(large), buy_weth_usdc_volume=usdc(buy),
                    sell_weth_usdc_volume=usdc(sell), unclassified_usdc_volume=usdc(volume - buy - sell),
                    usdc_volume_numeric=float(Decimal(hour["usdc_volume"])),
                    large_volume_share=large / volume if volume else None,
                    directional_imbalance=imbalance,
                    absolute_flow_imbalance=abs(imbalance) if imbalance is not None else None,
                    current_return_bps=(10000 * math.log(hour["close_price"] / hour["open_price"])
                                        if hour["open_price"] is not None and hour["close_price"] is not None else None))
        day = hour["start_utc"][:10]
        record = daily.setdefault(day, {"day": day, "swap_count": 0, "volume_raw": 0})
        record["swap_count"] += len(group)
        record["volume_raw"] += volume
    daily_rows = [{"day": day, "swap_count": row["swap_count"], "usdc_volume": usdc(row["volume_raw"])}
                  for day, row in sorted(daily.items())]
    rows, excluded = align_samples(hours, plan)
    hour_by_start = {r["start"]: r for r in hours}
    eligible = []
    for row in rows:
        row["next_return_bps"] = hour_by_start[row["end"]]["current_return_bps"]
        if any(row[key] is None for key in FEATURE_UNITS):
            excluded["missing_common_feature"] = excluded.get("missing_common_feature", 0) + 1
        else:
            eligible.append(row)
    return hours, grid, daily_rows, eligible, excluded


def correlation(xs, ys):
    if len(xs) < 2:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    xx, yy = sum((x - mx)**2 for x in xs), sum((y - my)**2 for y in ys)
    return (sum((x - mx)*(y - my) for x, y in zip(xs, ys)) / math.sqrt(xx * yy)
            if xx > 0 and yy > 0 else None)


def describe(swaps, hours, daily, rows, plan):
    volume = sum(abs(s["amount0_raw"]) for s in swaps)
    large = [s for s in swaps if abs(s["amount0_raw"]) >= plan["large_swap_usdc"] * 10**6]
    large_volume = sum(abs(s["amount0_raw"]) for s in large)
    buy = sum(s["amount0_raw"] for s in swaps if s["amount0_raw"] > 0 and s["amount1_raw"] < 0)
    sell = sum(-s["amount0_raw"] for s in swaps if s["amount0_raw"] < 0 and s["amount1_raw"] > 0)
    test = [r for r in rows if r["phase"] == "test"]
    return {
        "concentration": {"swap_count": len(swaps), "large_swap_count": len(large),
                          "large_count_percentage": 100 * len(large) / len(swaps) if swaps else None,
                          "total_usdc_volume": usdc(volume), "large_usdc_volume": usdc(large_volume),
                          "large_volume_percentage": 100 * large_volume / volume if volume else None},
        "direction": {"buy_weth_usdc_volume": usdc(buy), "sell_weth_usdc_volume": usdc(sell),
                      "unclassified_usdc_volume": usdc(volume - buy - sell),
                      "swap_net_usdc_to_pool": usdc(sum(s["amount0_raw"] for s in swaps)),
                      "directional_imbalance": (buy - sell) / (buy + sell) if buy + sell else None,
                      "zero_leg_swaps": sum(h["zero_leg_swaps"] for h in hours)},
        "daily_peaks": {"most_swaps": max(daily, key=lambda r: (r["swap_count"], r["day"])),
                        "most_volume": max(daily, key=lambda r: (Decimal(r["usdc_volume"]), r["day"]))},
        "direction_and_returns": {
            "scope": "Descriptive Pearson correlations on eligible test hours; no significance test or directional forecast model.",
            "hours": len(test),
            "same_hour_correlation": correlation([r["directional_imbalance"] for r in test],
                                                 [r["current_return_bps"] for r in test]),
            "next_hour_correlation": correlation([r["directional_imbalance"] for r in test],
                                                 [r["next_return_bps"] for r in test])}}


def fit_question(rows, question, config):
    samples = copy.deepcopy(rows)
    train = [r for r in samples if r["phase"] == "train"]
    test = [r for r in samples if r["phase"] == "test"]
    if len(train) < 24 or len(test) < 12:
        raise DataError("Too few eligible hours for exploratory prediction comparisons.")
    threshold = quantile([r[question["feature"]] for r in train], config["signal_quantile"])
    for row in samples:
        row["signal"] = (row[question["feature"]] >= threshold
                         and row["large_swap_count"] >= question["minimum_large_swaps"])
    base, augmented = fit_ols(train), fit_ols(train, True)
    for row in samples:
        for key, fit in (("base", base), ("augmented", augmented)):
            row["prediction_" + key] = max(0.0, fit["intercept"] + fit["current_rv_coefficient"] * row["current_rv_bps"]
                                           + fit["signal_coefficient"] * row["signal"])
    scores = {}
    for key in ("base", "augmented"):
        errors = [r["prediction_" + key] - r["next_rv_bps"] for r in test]
        scores[key] = {"mae_bps": statistics.mean(abs(e) for e in errors),
                       "rmse_bps": math.sqrt(statistics.mean(e*e for e in errors))}
    return {**question, "threshold": threshold, "threshold_training_hours": len(train),
            "base_fit": base, "augmented_fit": augmented,
            "test_groups": group_stats(test), "prediction_scores": scores,
            "mae_change_bps": scores["augmented"]["mae_bps"] - scores["base"]["mae_bps"]}, samples


def intervals(samples, plan, config):
    test = {r["decision_time"]: r for r in samples if r["phase"] == "test"}
    timeline = [test.get(t) for t in range(epoch(plan["split_utc"]), epoch(plan["end_utc_exclusive"]), 3600)]
    rng = random.Random(plan["random_seed"])
    effects, changes = [], []
    for _ in range(plan["bootstrap_repetitions"]):
        draw = []
        while len(draw) < len(timeline):
            begin = rng.randrange(len(timeline))
            draw.extend(timeline[(begin + j) % len(timeline)] for j in range(plan["bootstrap_block_hours"]))
        draw = [r for r in draw[:len(timeline)] if r is not None]
        if not draw:
            continue
        effect = group_stats(draw)["difference_bps"]
        if effect is not None:
            effects.append(effect)
        changes.append(statistics.mean(abs(r["prediction_augmented"] - r["next_rv_bps"])
                                       - abs(r["prediction_base"] - r["next_rv_bps"]) for r in draw))
    family_size = 2 * len(config["questions"])
    tail = config["family_alpha"] / (2 * family_size)
    return {"comparisons_in_family": family_size,
            "adjusted_marginal_level": 1 - config["family_alpha"] / family_size,
            "valid_effect_repetitions": len(effects), "valid_mae_repetitions": len(changes),
            "effect_ci95_bps": [quantile(effects, .025), quantile(effects, .975)],
            "mae_change_ci95_bps": [quantile(changes, .025), quantile(changes, .975)],
            "effect_adjusted_interval_bps": [quantile(effects, tail), quantile(effects, 1-tail)],
            "mae_change_adjusted_interval_bps": [quantile(changes, tail), quantile(changes, 1-tail)]}


def analyze_questions(swaps, hours, daily, rows, excluded, plan, config):
    questions, predictions = [], []
    for definition in config["questions"]:
        result, samples = fit_question(rows, definition, config)
        result["uncertainty"] = intervals(samples, plan, config)
        groups, uncertainty = result["test_groups"], result["uncertainty"]
        enough = min(groups["signal_hours"], groups["non_signal_hours"]) >= config["minimum_test_group_hours"]
        effect_low = uncertainty["effect_adjusted_interval_bps"][0]
        mae_high = uncertainty["mae_change_adjusted_interval_bps"][1]
        result["sample_size_gate_passed"] = enough
        result["positive_association_in_exploratory_intervals"] = enough and effect_low is not None and effect_low > 0
        result["prediction_improvement_in_exploratory_intervals"] = enough and mae_high is not None and mae_high < 0
        result["conclusion"] = (
            "信号或对照小时不足，仅报告描述值，不能作稳定性判断。" if not enough else
            "本次探索性区间支持相对当前波动率基线的误差改善，仍需全新数据验证。"
            if result["prediction_improvement_in_exploratory_intervals"] else
            "本次探索性区间未支持相对当前波动率基线的预测改善。")
        questions.append(result)
        predictions.extend({"question_id": definition["id"], **r} for r in samples)
    return {"suite_id": config["suite_id"], "pool": plan["pool"],
            "period_utc": {"start_inclusive": plan["start_utc"], "end_exclusive": plan["end_utc_exclusive"]},
            "split_utc": plan["split_utc"], "train_hours": sum(r["phase"] == "train" for r in rows),
            "test_hours": sum(r["phase"] == "test" for r in rows), "excluded_hours": excluded,
            "descriptive": describe(swaps, hours, daily, rows, plan), "questions": questions,
            "method": {"threshold_policy": config["calibration_policy"], "history_policy": config["history_policy"],
                       "multiplicity_policy": config["multiplicity_policy"],
                       "bootstrap_block_hours": plan["bootstrap_block_hours"],
                       "bootstrap_repetitions": plan["bootstrap_repetitions"],
                       "target": "Next-hour realized volatility in non-annualized bps; not a return or profit.",
                       "flow_definition": "(buy-WETH USDC volume - sell-WETH USDC volume) / their sum; zero-leg swaps excluded from directional volume."},
            "limitations": [
                "只有十天、单池、重复使用的探索性样本；不能把新增题目当成全新独立验证或已验证的金融规律。",
                "区间来自固定训练模型上的六小时区块 bootstrap；多重比较校正只针对新增三题的六项比较，覆盖率为近似，不涵盖此前探索和模型选择。",
                "金额先用整数与 Decimal 汇总，统计拟合使用浮点数。净 USDC 入池只涉及 Swap，不代表全市场资本流入。",
                "方向与收益的相关系数只是描述值，尚未检验显著性、拟合方向预测或计算扣费收益。",
                "尚无 Mint/Burn 金额与区间分析、完整流动性状态、交易者身份或因果识别。",
                "原始数据通过本地一致性检查，但来源真实性和历史完整性仍未由独立提供者复核。"]}, predictions


def facts(analysis, prefix, refs):
    values = {"train_hours": (analysis["train_hours"], "hours"), "test_hours": (analysis["test_hours"], "hours")}
    for group, content in analysis["descriptive"].items():
        if group == "daily_peaks":
            for name, row in content.items():
                values[f"{group}/{name}/swap_count"] = (row["swap_count"], "events")
                values[f"{group}/{name}/usdc_volume"] = (row["usdc_volume"], "USDC")
            continue
        for key, value in content.items():
            if key == "scope":
                continue
            unit = ("percent" if "percentage" in key else "hours" if key == "hours" else
                    "events" if key in ("swap_count", "large_swap_count", "zero_leg_swaps") else
                    "USDC" if "usdc" in key else "ratio")
            values[f"{group}/{key}"] = (value, unit)
    for q in analysis["questions"]:
        name = q["id"]
        values[f"{name}/threshold"] = (q["threshold"], q["unit"])
        for key in ("signal_hours", "non_signal_hours", "signal_mean_rv_bps", "non_signal_mean_rv_bps", "difference_bps"):
            values[f"{name}/{key}"] = (q["test_groups"][key], "hours" if key.endswith("hours") else "bps")
        for model in ("base", "augmented"):
            for metric, value in q["prediction_scores"][model].items():
                values[f"{name}/{model}/{metric}"] = (value, "bps")
        values[f"{name}/mae_change_bps"] = (q["mae_change_bps"], "bps")
        for key, interval in q["uncertainty"].items():
            if isinstance(interval, list):
                for side, value in zip(("lower", "upper"), interval):
                    values[f"{name}/{key}/{side}"] = (value, "bps")
    return [{"id": f"{prefix}/{name}", "metric": name,
             "value": None if value is None else format(value, ".8f") if isinstance(value, float) else str(value),
             "unit": unit, "evidence_ids": refs} for name, (value, unit) in values.items()]


def render_report(a):
    def number(value):
        return "不可估计" if value is None else f"{value:.4f}"
    d = a["descriptive"]
    c, f, peaks, r = [d[k] for k in ("concentration", "direction", "daily_peaks", "direction_and_returns")]
    lines = ["# 扩展链上研究问题：七题探索性测试", "",
             f"范围：{a['period_utc']['start_inclusive']} 至 {a['period_utc']['end_exclusive']}（右端不含）。",
             f"有效训练 {a['train_hours']} 小时，测试 {a['test_hours']} 小时；切分 {a['split_utc']}。", "",
             "## 描述性问题", "",
             f"1. **大额交易贡献多少金额？** {c['large_swap_count']} / {c['swap_count']} 条 Swap，占次数 {number(c['large_count_percentage'])}%；大额 USDC 成交量 {c['large_usdc_volume']}，占金额 {number(c['large_volume_percentage'])}%。",
             f"2. **池内买卖方向如何？** 买入 WETH 的 USDC 金额 {f['buy_weth_usdc_volume']}，卖出 {f['sell_weth_usdc_volume']}；Swap 净 USDC 入池 {f['swap_net_usdc_to_pool']}。零侧金额事件 {f['zero_leg_swaps']} 条，未分类方向金额 {f['unclassified_usdc_volume']} USDC。不是全市场资金净流入。",
             f"3. **次数最多与成交额最高是同一天吗？** 次数最多为 {peaks['most_swaps']['day']}（{peaks['most_swaps']['swap_count']} 次）；金额最高为 {peaks['most_volume']['day']}（{peaks['most_volume']['usdc_volume']} USDC）。",
             f"4. **方向不平衡与收益有什么关系？** 测试段同小时 Pearson 相关系数 {number(r['same_hour_correlation'])}，下一小时 {number(r['next_hour_correlation'])}；样本 {r['hours']} 小时。仅为描述，不等于方向预测能力或因果关系。", "",
             "## 新增预测问题", "",
             "各特征的高值阈值仅从有效训练小时确定；分位数与各题额外条件见 questions_plan.json。各题使用相同样本和仅当前波动率 OLS 基线。负预测截为零。", "",
             "| 问题 | 测试信号/对照小时 | 下一小时RV差值 bps | 基线MAE bps | 加信号MAE bps | MAE变化 bps |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for q in a["questions"]:
        g, scores = q["test_groups"], q["prediction_scores"]
        lines.append(f"| {q['question']} | {g['signal_hours']}/{g['non_signal_hours']} | {number(g['difference_bps'])} | {number(scores['base']['mae_bps'])} | {number(scores['augmented']['mae_bps'])} | {number(q['mae_change_bps'])} |")
    lines += ["", "MAE 变化 = 加信号模型减基线，负值表示误差减小。以下为六项比较做 Bonferroni 拓宽后的近似区间；未校正95%区间也保存在 analysis.json。"]
    for q in a["questions"]:
        u = q["uncertainty"]
        lines += ["", f"- **{q['id']}**：阈值 {number(q['threshold'])} {q['unit']}；效应区间 {u['effect_adjusted_interval_bps']} bps；MAE变化区间 {u['mae_change_adjusted_interval_bps']} bps。{q['conclusion']}"]
    lines += ["", "## 方法与证据", "", a["method"]["history_policy"], "", a["method"]["multiplicity_policy"], "",
              "完整逐小时特征、逐题预测、五分钟价格和每日汇总分别保存在 CSV；输入、源码、参数与输出哈希见 manifest.json。没有启动微调、RPC采集或交易。", "",
              "## 局限", "", *["- " + item for item in a["limitations"]], ""]
    return "\n".join(lines)


def run_questions(*, plan_path=PLAN, base_plan_path=BASE_PLAN, data_dir=None, output_root=None, progress=None):
    emit = progress or (lambda message: None)
    paths = [Path(plan_path), Path(base_plan_path)]
    digests = [sha256(p) for p in paths]
    config, plan = load_questions(paths[0]), load_plan(paths[1])
    emit("正在审计原始数据，计算成交规模、方向与小时特征…")
    swaps, sources = load_swaps(plan, data_dir)
    hours, grid, daily, rows, excluded = build_features(swaps, plan)
    emit("正在检验三个新增预测假设，保留所有结果并估计多重比较区间…")
    analysis, predictions = analyze_questions(swaps, hours, daily, rows, excluded, plan, config)
    if any(sha256(p) != digest for p, digest in zip(paths, digests)):
        raise DataError("Question plans changed during computation.")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    folder = (Path(output_root) if output_root else ROOT / "reports/questions") / run_id
    folder.mkdir(parents=True, exist_ok=False)
    write_json(folder / "questions_plan.json", config)
    write_json(folder / "study_plan.json", plan)
    write_json(folder / "analysis.json", analysis)
    for name, records in (("hourly_features.csv", hours), ("prices_5m.csv", grid),
                          ("predictions.csv", predictions), ("daily_metrics.csv", daily)):
        write_csv(folder / name, records)
    (folder / "report.md").write_text(render_report(analysis), encoding="utf-8")
    code = [Path(__file__), ROOT / "onchain_agent/research.py", ROOT / "onchain_agent/data_tools.py",
            ROOT / "onchain_agent/raw_data.py", ROOT / "scripts/audit_data.py", ROOT / "requirements.txt"]
    write_json(folder / "manifest.json", {"status": "complete", "run_id": run_id, "python": sys.version,
               "data_sources": sources, "questions_plan_sha256": digests[0], "base_plan_sha256": digests[1],
               "source_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in code},
               "output_sha256": {p.name: sha256(p) for p in sorted(folder.iterdir()) if p.is_file()}})
    prefix = "questions:" + run_id
    refs = [{"id": prefix + ":" + name, "file": str((folder/name).resolve().relative_to(ROOT))
             if folder.resolve().is_relative_to(ROOT) else str((folder/name).resolve()),
             "sha256": sha256(folder/name)} for name in ("analysis.json", "manifest.json")]
    result = {"status": "ok", "data_mode": "historical_research", "study_complete": True,
              **analysis, "source_refs": refs, "facts": facts(analysis, prefix, [r["id"] for r in refs])}
    emit("扩展研究完成，报告与证据已保存：" + str(folder))
    return result, folder


def get_research_questions():
    from .progress import record_progress
    return run_questions(progress=record_progress)[0]
