"""Export presentation figures and exact supporting tables from local raw swaps.

Run: python -m onchain_agent.transaction_charts --start 2026-10-01 --end 2026-10-11
Dates are UTC; end is exclusive. No LLM, RPC, training, or processed inputs.
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from pathlib import Path

from .data_tools import Dataset, DataError, ROOT, parse_date, sha256
from .research import load_swaps, write_csv, write_json

SCALE = 10**6
THRESHOLD = 100000 * SCALE
BINS = [("<100", 0, 100 * SCALE), ("100–1k", 100 * SCALE, 1000 * SCALE),
        ("1k–10k", 1000 * SCALE, 10000 * SCALE),
        ("10k–100k", 10000 * SCALE, THRESHOLD), (">=100k", THRESHOLD, None)]
BLUE, TEAL, ORANGE = "#559FD5", "#168D88", "#D98A32"
NAVY, MUTED, PALE = "#203751", "#61738A", "#DCE8F3"


def usdc(raw):
    with localcontext() as ctx:
        ctx.prec = 50
        return format(Decimal(raw) / SCALE, "f")


def percentage(numerator, denominator):
    with localcontext() as ctx:
        ctx.prec = 28
        return format(Decimal(numerator) * 100 / denominator, "f") if denominator else None


def aggregate_swaps(swaps, dates):
    """Accumulate integer amounts; explicit zero-hour rows follow validated coverage."""
    days = {day: {"date_utc": day, "swap_count": 0, "volume_raw": 0,
                  "large_count": 0, "large_raw": 0, "buy_raw": 0, "sell_raw": 0,
                  "unclassified_raw": 0, "unclassified_count": 0, "signed_raw": 0}
            for day in dates}
    hours = {(day, hour): {"date_utc": day, "hour_utc": hour, "swap_count": 0, "volume_raw": 0,
                           "large_count": 0, "large_raw": 0}
             for day in dates for hour in range(24)}
    bins = [{"size_bin_usdc": label, "lower_inclusive_usdc": usdc(low),
             "upper_exclusive_usdc": usdc(high) if high is not None else None,
             "swap_count": 0, "volume_raw": 0} for label, low, high in BINS]
    for swap in swaps:
        stamp = datetime.fromtimestamp(swap["timestamp"], timezone.utc)
        day, hour = stamp.date().isoformat(), stamp.hour
        if day not in days:
            raise DataError("Swap outside requested chart interval.")
        amount0, amount1 = swap["amount0_raw"], swap["amount1_raw"]
        amount = abs(amount0)
        row = days[day]
        row["swap_count"] += 1
        row["volume_raw"] += amount
        row["signed_raw"] += amount0
        if amount >= THRESHOLD:
            row["large_count"] += 1
            row["large_raw"] += amount
        if amount0 > 0 and amount1 < 0:
            row["buy_raw"] += amount
        elif amount0 < 0 and amount1 > 0:
            row["sell_raw"] += amount
        else:
            row["unclassified_raw"] += amount
            row["unclassified_count"] += 1
        hours[day, hour]["swap_count"] += 1
        hours[day, hour]["volume_raw"] += amount
        if amount >= THRESHOLD:
            hours[day, hour]["large_count"] += 1
            hours[day, hour]["large_raw"] += amount
        for bucket, (_, low, high) in zip(bins, BINS):
            if low <= amount and (high is None or amount < high):
                bucket["swap_count"] += 1
                bucket["volume_raw"] += amount
                break
    total_raw = sum(row["volume_raw"] for row in days.values())
    count = sum(row["swap_count"] for row in days.values())
    daily = []
    for row in days.values():
        daily.append({"date_utc": row["date_utc"], "swap_count": row["swap_count"],
                      "usdc_volume": usdc(row["volume_raw"]), "large_swap_count": row["large_count"],
                      "large_usdc_volume": usdc(row["large_raw"]),
                      "large_count_percentage": percentage(row["large_count"], row["swap_count"]),
                      "large_volume_percentage": percentage(row["large_raw"], row["volume_raw"]),
                      "buy_weth_usdc_volume": usdc(row["buy_raw"]),
                      "sell_weth_usdc_volume": usdc(row["sell_raw"]),
                      "unclassified_usdc_volume": usdc(row["unclassified_raw"]),
                      "unclassified_swap_count": row["unclassified_count"],
                      "swap_net_usdc_to_pool": usdc(row["signed_raw"]),
                      "directional_imbalance_percentage": percentage(row["buy_raw"] - row["sell_raw"],
                                                                     row["buy_raw"] + row["sell_raw"])})
    totals = {key: sum(row[key] for row in days.values()) for key in
              ("large_count", "large_raw", "buy_raw", "sell_raw", "unclassified_raw", "unclassified_count", "signed_raw")}
    return {"daily": daily,
            "hourly": [{"date_utc": row["date_utc"], "hour_utc": row["hour_utc"],
                        "swap_count": row["swap_count"], "usdc_volume": usdc(row["volume_raw"]),
                        "large_swap_count": row["large_count"], "large_usdc_volume": usdc(row["large_raw"])}
                       for row in hours.values()],
            "size_distribution": [{**{k: v for k, v in row.items() if k != "volume_raw"},
                                   "usdc_volume": usdc(row["volume_raw"]),
                                   "count_percentage": percentage(row["swap_count"], count),
                                   "volume_percentage": percentage(row["volume_raw"], total_raw)} for row in bins],
            "concentration": {"large_swap_count": totals["large_count"],
                              "large_usdc_volume": usdc(totals["large_raw"]),
                              "large_count_percentage": percentage(totals["large_count"], count),
                              "large_volume_percentage": percentage(totals["large_raw"], total_raw)},
            "direction": {"buy_weth_usdc_volume": usdc(totals["buy_raw"]),
                          "sell_weth_usdc_volume": usdc(totals["sell_raw"]),
                          "unclassified_usdc_volume": usdc(totals["unclassified_raw"]),
                          "unclassified_swap_count": totals["unclassified_count"],
                          "swap_net_usdc_to_pool": usdc(totals["signed_raw"])}}


def analyze(start, end, data_dir=None):
    dataset = Dataset(data_dir)
    reference = dataset.get_period_metrics(start, end)
    plan = {"start_utc": start + "T00:00:00+00:00", "end_utc_exclusive": end + "T00:00:00+00:00"}
    swaps, sources = load_swaps(plan, data_dir)
    signature = lambda refs: [(r["id"], r["sha256"], r["fetch_status_sha256"]) for r in refs]
    if signature(reference["source_refs"]) != signature(sources):
        raise DataError("Raw inputs changed between daily validation and Swap decoding.")
    derived = aggregate_swaps(swaps, [row["date_utc"] for row in reference["daily_metrics"]])
    for row, expected in zip(derived["daily"], reference["daily_metrics"]):
        if (row["swap_count"] != expected["swap_count"]
                or Decimal(row["usdc_volume"]) != Decimal(expected["usdc_volume"])
                or row["large_swap_count"] != expected["large_trade_count"]):
            raise DataError("Chart calculations do not reconcile with the daily raw metrics.")
        row["mean_swap_usdc"] = expected["mean_swap_usdc"]
    return {"period_utc": reference["period_utc"], "pool": reference["pool"],
            "data_quality": reference["data_quality"],
            "totals": reference["metrics"], **derived, "source_refs": sources,
            "definitions": {**reference["definitions"],
                "large_volume_percentage": "100 * sum(abs(amount0) for swaps >=100000 USDC) / sum(abs(amount0)).",
                "direction": "Trader perspective: buy WETH if amount0>0 and amount1<0; sell if amount0<0 and amount1>0. Others unclassified.",
                "directional_imbalance_percentage": "100 * (buy USDC volume - sell USDC volume) / (buy + sell); null for no classified volume.",
                "swap_net_usdc_to_pool": "Signed sum(amount0)/1e6 from swaps in this pool; not market-wide capital flow.",
                "hourly": "UTC bins [hour, hour+1); zero bins retained only after full local-day validation.",
                "size_distribution": "Fixed USDC-side size bins, lower inclusive and upper exclusive; zero-size events stay in <100."},
            "limitations": reference["limitations"] + [
                "Historical descriptive analysis only; no prediction, trader identity, causality, or trading-profit claim.",
                "Hourly peaks are observations in this sample, not evidence of a recurring seasonal pattern.",
                "Charts round display values; exact decimal strings and all source hashes are saved alongside them."]}


def period_label(analysis):
    first = parse_date(analysis["period_utc"]["start_inclusive"])
    last = parse_date(analysis["period_utc"]["end_exclusive"]) - timedelta(days=1)
    return f"{first:%b %d} – {last:%b %d, %Y} (UTC)"


def draw(analysis, folder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.ticker import FuncFormatter, PercentFormatter

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12, "text.color": NAVY,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.spines.left": False, "axes.edgecolor": "#CED8E3",
                         "savefig.facecolor": "white", "svg.fonttype": "none", "pdf.fonttype": 42})
    daily, totals, concentration = analysis["daily"], analysis["totals"], analysis["concentration"]
    n = len(daily)
    x = np.arange(n)
    labels = [parse_date(r["date_utc"]).strftime("%d") for r in daily]
    volumes = np.array([float(r["usdc_volume"]) / 1e6 for r in daily])
    counts = np.array([r["swap_count"] for r in daily])
    means = np.array([float(r["mean_swap_usdc"]) if r["mean_swap_usdc"] is not None else np.nan for r in daily])
    figures = []
    period = period_label(analysis)

    def figure(title, insight, footer="USDC side only; both swap directions counted. Historical descriptive analysis."):
        fig = plt.figure(figsize=(16, 9), facecolor="white")
        fig.text(.07, .94, title, fontsize=25, weight="bold", va="top")
        fig.text(.07, .88, f"{period}  |  One Ethereum Uniswap v3 USDC/WETH pool", fontsize=12, color=MUTED)
        fig.text(.07, .815, insight, fontsize=15, weight="medium", color=NAVY)
        fig.text(.07, .065, footer, fontsize=10, color=MUTED)
        fig.text(.07, .035, f"Source: local raw logs  |  Pool {analysis['pool']}  |  Independent chain verification pending", fontsize=9, color=MUTED)
        return fig

    def style(ax, ylabel=None, dates=True):
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#E6ECF2", linewidth=.8)
        ax.tick_params(axis="both", length=0, pad=9)
        if ylabel:
            ax.set_ylabel(ylabel, labelpad=12)
        if dates:
            stride = max(1, (n + 14) // 15)
            indices = list(range(0, n, stride))
            if n - 1 not in indices:
                indices.append(n - 1)
            ax.set_xticks(indices, [labels[i] for i in indices])
            ax.set_xlabel("UTC date (day of month)", labelpad=10)
        ax.margins(x=.035)

    def volume_plot(ax, values=True):
        bars = ax.bar(x, volumes, color=[NAVY if i == int(volumes.argmax()) else BLUE for i in x], width=.55)
        if values and n <= 16:
            ax.bar_label(bars, labels=[f"{v:.2f}" for v in volumes], padding=7, fontsize=12, color=NAVY)
        style(ax, "USDC volume (millions)")
        ax.set_ylim(0, max(1, volumes.max()) * 1.18)

    total_m = float(totals["usdc_volume"]) / 1e6
    peak_count, peak_volume = int(counts.argmax()), int(volumes.argmax())
    fig = figure("Daily USDC Trading Volume",
                 f"Total: {total_m:,.2f}M USDC   |   {totals['swap_count']:,} swap events   |   Peak volume: {daily[peak_volume]['date_utc']}")
    volume_plot(fig.add_axes([.09, .20, .85, .54]))
    figures.append(("01_daily_usdc_volume", fig))

    fig = figure("Trading Activity and Average Swap Size",
                 f"Most swaps: {daily[peak_count]['date_utc']}   |   Highest volume: {daily[peak_volume]['date_utc']}   |   Counts and value measure different things")
    axes = fig.subplots(2, 1, gridspec_kw={"left": .09, "right": .94, "bottom": .19, "top": .74, "hspace": .38})
    bars = axes[0].bar(x, counts, width=.55, color=TEAL)
    if n <= 16:
        axes[0].bar_label(bars, labels=[f"{v:,}" for v in counts], padding=4, fontsize=10)
    axes[0].set_ylim(0, max(1, counts.max()) * 1.28)
    style(axes[0], "Swap events")
    axes[0].set_xlabel("")
    axes[0].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    axes[1].plot(x, means, color=ORANGE, marker="o", lw=2.5, markersize=6)
    axes[1].set_ylim(bottom=0)
    style(axes[1], "Mean size (USDC / swap)")
    axes[1].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    figures.append(("02_activity_and_trade_size", fig))

    large_count = float(concentration["large_count_percentage"] or 0)
    large_volume = float(concentration["large_volume_percentage"] or 0)

    def concentration_plot(ax):
        for y, value in enumerate((large_count, large_volume)):
            ax.barh(y, value, color=ORANGE, height=.38)
            ax.barh(y, 100-value, left=value, color=PALE, height=.38)
            ax.text(0, y-.28, f"Large swaps: {value:.3f}%", color=ORANGE, weight="bold", fontsize=13)
        ax.set_yticks([0, 1], ["Share of swap events", "Share of USDC volume"])
        ax.set_ylim(1.45, -.6)
        ax.set_xlim(0, 100)
        ax.xaxis.set_major_formatter(PercentFormatter())
        ax.tick_params(length=0, pad=10)
        ax.set_xlabel("Large swaps (orange) vs. all remaining swaps (pale blue)", labelpad=14)

    fig = figure("Large Swaps: Frequency vs. Volume Contribution",
                 f"{concentration['large_swap_count']:,} swaps of at least 100,000 USDC   |   {float(concentration['large_usdc_volume'])/1e6:,.2f}M USDC in volume",
                 "Large = USDC-side amount >=100,000 per Swap event. Size does not identify whales, institutions or unique traders.")
    concentration_plot(fig.add_axes([.22, .23, .71, .48]))
    figures.append(("03_large_swap_concentration", fig))

    distribution = analysis["size_distribution"]
    fig = figure("How Trade Size Changes the Picture",
                 "Compare the share of events with the share of turnover in each fixed USDC size band",
                 "Bins are lower-inclusive and upper-exclusive. The final bin includes exactly 100,000 USDC; zero-size swaps remain in <100.")
    ax = fig.add_axes([.13, .22, .79, .50])
    positions = np.arange(len(distribution))
    for offset, key, color, label in ((-.18, "count_percentage", TEAL, "Share of swap events"),
                                      (.18, "volume_percentage", BLUE, "Share of USDC volume")):
        bars = ax.barh(positions + offset, [float(r[key] or 0) for r in distribution], height=.30, color=color, label=label)
        ax.bar_label(bars, fmt="%.2f%%", padding=6, fontsize=11)
    ax.set_yticks(positions, [r["size_bin_usdc"] for r in distribution])
    ax.invert_yaxis()
    ax.set(ylabel="Swap size (USDC)", xlabel="Share of period total", xlim=(0, 100))
    ax.xaxis.set_major_formatter(PercentFormatter())
    ax.tick_params(length=0, pad=10)
    ax.legend(frameon=False, loc="lower right")
    figures.append(("04_trade_size_distribution", fig))

    def heatmap(ax, field, cmap, unit):
        values = np.array([float(r[field]) for r in analysis["hourly"]]).reshape(n, 24)
        if field == "usdc_volume":
            values /= 1e6
        mesh = ax.imshow(values, cmap=cmap, aspect="auto", vmin=0, interpolation="nearest")
        ax.set_xticks(range(0, 24, 2))
        stride = max(1, (n + 13) // 14)
        ys = list(range(0, n, stride))
        ax.set_yticks(ys, [daily[i]["date_utc"][5:] for i in ys])
        ax.set(xlabel="Hour of day (UTC)", ylabel="UTC date")
        ax.tick_params(length=0, pad=6)
        return mesh, unit

    fig = figure("When Trading Activity Occurred",
                 "Each cell is one UTC hour: event intensity and turnover can peak at different times",
                 "Linear color scales, normalized separately by panel. Observed sample patterns are not proof of recurring seasonality.")
    axes = fig.subplots(1, 2, gridspec_kw={"left": .09, "right": .93, "bottom": .23, "top": .70, "wspace": .30})
    for ax, field, cmap, unit, title in ((axes[0], "swap_count", "GnBu", "Swap events / hour", "Event count"),
                                        (axes[1], "usdc_volume", "Blues", "USDC volume / hour (millions)", "Trading volume")):
        mesh, _ = heatmap(ax, field, cmap, unit)
        ax.set_title(title, fontsize=16, pad=14)
        fig.colorbar(mesh, ax=ax, orientation="horizontal", fraction=.06, pad=.18).set_label(unit)
    figures.append(("05_hourly_activity_heatmap", fig))

    fig = figure("Buy and Sell Activity in the Pool",
                 "Direction is defined from the trader's WETH perspective; both sides contribute to gross volume",
                 f"Unclassified: {analysis['direction']['unclassified_swap_count']:,} swaps, {float(analysis['direction']['unclassified_usdc_volume']):,.6f} USDC. Swap flow is not market-wide capital flow.")
    axes = fig.subplots(2, 1, gridspec_kw={"left": .09, "right": .94, "bottom": .19, "top": .74, "hspace": .42})
    for offset, key, color, label in ((-.19, "buy_weth_usdc_volume", TEAL, "Buy WETH"),
                                      (.19, "sell_weth_usdc_volume", BLUE, "Sell WETH")):
        axes[0].bar(x + offset, [float(r[key])/1e6 for r in daily], width=.36, color=color, label=label)
    style(axes[0], "USDC volume (millions)")
    axes[0].set_xlabel("")
    axes[0].legend(frameon=False, loc="upper left", ncol=2)
    imbalance = [float(r["directional_imbalance_percentage"]) if r["directional_imbalance_percentage"] is not None else np.nan for r in daily]
    bars = axes[1].bar(x, imbalance, color=[TEAL if v >= 0 else BLUE for v in imbalance], width=.55)
    axes[1].axhline(0, color=MUTED, lw=1)
    finite = [abs(v) for v in imbalance if np.isfinite(v)]
    bound = min(100, max(10, 5 * np.ceil((max(finite, default=0) * 1.3) / 5)))
    axes[1].set_ylim(-bound, bound)
    axes[1].text(.99, .93, f"Symmetric scale: +/-{bound:.0f}%", transform=axes[1].transAxes,
                 ha="right", fontsize=10, color=MUTED)
    if n <= 16:
        axes[1].bar_label(bars, labels=[f"{v:+.1f}%" if np.isfinite(v) else "" for v in imbalance], padding=4, fontsize=10)
    axes[1].yaxis.set_major_formatter(PercentFormatter())
    style(axes[1], "(Buy - sell) / (buy + sell)")
    figures.append(("06_buy_sell_activity", fig))

    fig = figure("Historical On-Chain Transaction Analysis",
                 f"{total_m:,.2f}M USDC volume   |   {totals['swap_count']:,} swaps   |   {totals['unique_swap_transactions']:,} distinct transactions")
    axes = fig.subplots(2, 2, gridspec_kw={"left": .09, "right": .94, "bottom": .16, "top": .73, "hspace": .70, "wspace": .48})
    volume_plot(axes[0, 0], values=False)
    axes[0, 0].set_title("Daily turnover", loc="left", fontsize=15)
    axes[0, 1].bar(x, counts, color=TEAL, width=.55)
    style(axes[0, 1], "Swap events")
    axes[0, 1].set_title("Daily event count", loc="left", fontsize=15)
    concentration_plot(axes[1, 0])
    axes[1, 0].set_yticklabels(["Event share", "Volume share"], fontsize=11)
    axes[1, 0].set_xlabel("Large swaps >=100k USDC (orange)", fontsize=10)
    axes[1, 0].set_title("Large-swap concentration", loc="left", fontsize=15, pad=10)
    mesh, _ = heatmap(axes[1, 1], "swap_count", "GnBu", "Swap events / hour")
    axes[1, 1].set_title("Hourly event count", loc="left", fontsize=15, pad=10)
    fig.colorbar(mesh, ax=axes[1, 1], fraction=.035, pad=.025).set_label("Events / hour", fontsize=9)
    figures.append(("00_analysis_overview", fig))

    with PdfPages(folder / "transaction_analysis.pdf") as pdf:
        for name, fig in [figures[-1], *figures[:-1]]:
            fig.savefig(folder / f"{name}.png", dpi=200)
            fig.savefig(folder / f"{name}.svg")
            pdf.savefig(fig)
            plt.close(fig)
    return [name for name, _ in figures]


def run(start, end, output=None):
    analysis = analyze(start, end)
    if analysis["totals"]["swap_count"] == 0 or Decimal(analysis["totals"]["usdc_volume"]) == 0:
        raise DataError("No nonzero swap volume in this interval; presentation charts are unavailable.")
    last = (parse_date(end) - timedelta(days=1)).isoformat()
    folder = Path(output) if output else ROOT / "reports/transaction_analysis" / f"{start}_to_{last}"
    folder.mkdir(parents=True, exist_ok=True)
    write_json(folder / "analysis.json", analysis)
    for name, rows in (("daily_metrics", analysis["daily"]), ("hourly_metrics", analysis["hourly"]),
                       ("trade_size_distribution", analysis["size_distribution"])):
        write_csv(folder / f"{name}.csv", rows)
    names = draw(analysis, folder)
    c = analysis["concentration"]
    descriptions = [
        ("01_daily_usdc_volume", "每日成交额", "展示交易规模及高峰。只统计 USDC 侧，不把 WETH 折算后重复相加。"),
        ("02_activity_and_trade_size", "交易次数与平均单笔金额", "区分高交易频率与高成交金额，不能从次数推断用户数。"),
        ("03_large_swap_concentration", "大额交易次数与金额贡献", f">=100,000 USDC 的 Swap 次数占比 {float(c['large_count_percentage']):.3f}%，成交额占比 {float(c['large_volume_percentage']):.3f}%。不推断交易者身份。"),
        ("04_trade_size_distribution", "交易规模分布", "固定金额区间同时展示次数占比与金额占比，说明不同交易规模的贡献。"),
        ("05_hourly_activity_heatmap", "日内活跃时段", "逐日逐小时展示次数和成交额，两张热图色标不同；短样本不足以证明稳定周期。"),
        ("06_buy_sell_activity", "池内买卖方向", "按交易者买入/卖出 WETH 定义方向；只分析本池 Swap，不能称为整个市场的资金净流入。"),
    ]
    peak_count = max(analysis["daily"], key=lambda r: r["swap_count"])
    peak_volume = max(analysis["daily"], key=lambda r: Decimal(r["usdc_volume"]))
    lines = [f"# 交易分析图表：{start} 至 {last}（UTC）", "",
             f"总成交额：**{analysis['totals']['usdc_volume']} USDC**；Swap 事件 **{analysis['totals']['swap_count']:,}** 条。",
             "统计口径：sum(abs(Swap.amount0_raw))/10^6；本池 token0 按 USDC/6 位精度处理；正负方向都计入成交额。", "",
             f"交易次数最高：{peak_count['date_utc']}，{peak_count['swap_count']:,} 条；成交额最高：{peak_volume['date_utc']}，{peak_volume['usdc_volume']} USDC。", "",
             "## 使用建议", "", "PPT 先放 01 介绍样本规模，再选 02、03 和 05 说明分析能力；00 总览适合总结页。全部图为英文，PNG 可直接插入 PPT，SVG 可无损缩放，PDF 包含七页。", "",
             "![分析总览](00_analysis_overview.png)", ""]
    for stem, title, description in descriptions:
        lines.extend([f"## {title}", "", description, "", f"![{title}]({stem}.png)", ""])
    lines.extend(["## 复现与范围", "", f"`.venv/bin/python -m onchain_agent.transaction_charts --start {start} --end {end}`", "",
                  "end 为 UTC 不包含的结束日期。原始 NDJSON 和采集状态经过本地校验；没有读取 processed、调用模型、访问 RPC 或重新训练。",
                  "这是历史描述性分析，不是实时系统或预测有效性的证明。图中值经舍入，CSV/JSON 保存精确金额，manifest.json 保存输入和输出哈希。独立链上来源和全天完整性仍待复核。", "",
                  "这些逐小时方向和分布图由独立绘图命令生成，不意味着已新增相同功能的 MCP 工具。", ""])
    (folder / "guide.md").write_text("\n".join(lines), encoding="utf-8")
    import matplotlib
    import numpy
    source_paths = [Path(__file__), ROOT / "onchain_agent/raw_data.py", ROOT / "onchain_agent/data_tools.py", ROOT / "onchain_agent/research.py", ROOT / "requirements-research.txt"]
    write_json(folder / "manifest.json", {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(), "period_utc": analysis["period_utc"],
        "pool": analysis["pool"], "data_sources": analysis["source_refs"], "python": sys.version,
        "versions": {"matplotlib": matplotlib.__version__, "numpy": numpy.__version__},
        "source_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in source_paths},
        "output_sha256": {p.name: sha256(p) for p in sorted(folder.iterdir()) if p.is_file() and p.suffix != ".zip" and p.name != "manifest.json"},
        "limitations": analysis["limitations"],
    })
    with zipfile.ZipFile(folder / "presentation_figures.zip", "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(folder.iterdir()):
            if path.is_file() and path.suffix != ".zip":
                bundle.write(path, path.name)
    return analysis, folder, names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2026-10-01", help="UTC date, inclusive")
    parser.add_argument("--end", default="2026-10-11", help="UTC date, exclusive")
    parser.add_argument("--output", type=Path, help="Output directory (default: reports/transaction_analysis/<dates>)")
    args = parser.parse_args()
    analysis, folder, _ = run(args.start, args.end, args.output)
    print(json.dumps({"period_utc": analysis["period_utc"], "totals": analysis["totals"],
                      "concentration": analysis["concentration"], "output": str(folder.resolve())}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
