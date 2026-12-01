"""Export reproducible English slides for volume attribution and hourly concentration."""

import argparse
import json
from datetime import timedelta
from pathlib import Path

from .data_tools import ROOT, parse_date, sha256
from .research import write_csv
from .trade_structure import compare_volume_drivers, get_trade_structure
from .transaction_charts import analyze


def export(a_day, b_day, output=None):
    a_end, b_end = [(parse_date(day) + timedelta(days=1)).isoformat() for day in (a_day, b_day)]
    drivers = compare_volume_drivers(a_day, a_end, b_day, b_end)
    structure = get_trade_structure(b_day, b_end)
    analysis = analyze(b_day, b_end)
    if analysis["source_refs"] != structure["source_refs"]:
        raise ValueError("Inputs changed between structure calculations and chart export.")
    b_refs = [ref for ref in drivers["source_refs"] if ref["date_utc"] == b_day]
    if b_refs != structure["source_refs"]:
        raise ValueError("Inputs changed between volume attribution and structure calculation.")
    folder = Path(output or ROOT / "reports/structure_analysis" / f"{a_day}_vs_{b_day}")
    folder.mkdir(parents=True, exist_ok=True)
    for name, value in [("volume_drivers", drivers), ("trade_structure", structure)]:
        (folder / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    write_csv(folder / "hourly.csv", analysis["hourly"])

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13, "text.color": "#203751",
                         "axes.spines.top": False, "axes.spines.right": False, "svg.fonttype": "none"})
    blue, orange, teal = "#559FD5", "#D98A32", "#168D88"

    def canvas(title, subtitle):
        fig = plt.figure(figsize=(16, 9), facecolor="white")
        fig.text(.07, .94, title, fontsize=27, weight="bold", va="top")
        fig.text(.07, .865, subtitle, fontsize=14)
        fig.text(.07, .065, "One Ethereum Uniswap v3 USDC/WETH pool | UTC | USDC side only | Local raw snapshots", fontsize=11)
        fig.text(.07, .035, "Descriptive evidence; not causal proof or a trading signal. Independent chain verification remains pending.", fontsize=10, color="#61738A")
        return fig

    effects = drivers["decomposition"]
    change = float(effects["volume_change_usdc"]) / 1e6
    fig = canvas("Why did trading volume change?", f"{a_day} vs {b_day} | Net volume change: {change:+.2f} million USDC")
    ax = fig.add_axes([.08, .22, .30, .53])
    vals = [float(drivers[f"metrics_{period}"]["usdc_volume"]) / 1e6 for period in ("a", "b")]
    ax.bar([a_day, b_day], vals, color=[blue, teal], width=.5)
    ax.set_ylabel("USDC volume (millions)")
    ax.set_ylim(0, max(vals + [1]) * 1.2)
    for index, value in enumerate(vals):
        ax.text(index, value, f"{value:.2f}", ha="center", va="bottom", fontsize=16)
    ax = fig.add_axes([.53, .29, .40, .39])
    if effects["count_contribution_usdc"] is not None:
        contribution = [float(effects[key]) / 1e6 for key in ("count_contribution_usdc", "mean_size_contribution_usdc")]
        ax.barh(["Swap count", "Mean swap size"], contribution, color=[orange, teal], height=.5)
        ax.axvline(0, color="#61738A", linewidth=1)
        ax.margins(x=.23)
        for index, value in enumerate(contribution):
            ax.annotate(f"{value:+.2f}", (value, index), xytext=(6 if value >= 0 else -6, 0),
                        textcoords="offset points", va="center", ha="left" if value >= 0 else "right", fontsize=15)
        ax.set_xlabel("Contribution to change (million USDC)")
    else:
        ax.text(.5, .5, "Count/size attribution is undefined\nwhen either day has no swaps.", ha="center")
        ax.set_axis_off()
    fig.text(.52, .19, "Symmetric decomposition of volume = count × mean size.\nOpposing contributions are allowed; they sum to the net change.", fontsize=11)
    figures = [("01_volume_drivers", fig)]

    concentration = structure["concentration"]
    large_pct = concentration["top_hours_large_volume_percentage"]
    ordinary_pct = concentration["same_hours_ordinary_volume_percentage"]
    pct = lambda value: f"{float(value):.2f}%" if value is not None else "n/a"
    fig = canvas("When were large swaps concentrated?", f"{b_day} | Large swaps: USDC-side size ≥ 100,000 | All qualifying swaps included")
    ax = fig.add_axes([.08, .27, .85, .46])
    hours = analysis["hourly"]
    large = [float(h["large_usdc_volume"]) / 1e6 for h in hours]
    ordinary = [(float(h["usdc_volume"]) - float(h["large_usdc_volume"])) / 1e6 for h in hours]
    ax.bar(range(24), ordinary, color=blue, label="Ordinary swaps (<100k USDC)", width=.72)
    ax.bar(range(24), large, bottom=ordinary, color=orange, label="Large swaps (≥100k USDC)", width=.72)
    ax.set_xticks(range(24))
    ax.set_xlabel("Hour (UTC)")
    ax.set_ylabel("USDC volume (millions)")
    ax.legend(frameon=False, loc="upper left")
    selected = ", ".join(f"{r['hour_utc']:02}:00" for r in structure["top_large_hours"])
    fig.text(.08, .185, f"Top hours by large-swap volume: {selected or 'none'}", fontsize=16, weight="bold")
    fig.text(.08, .14, f"Share of all large-swap volume: {pct(large_pct)} | Share of ordinary volume in the same hours: {pct(ordinary_pct)}", fontsize=14)
    figures.append(("02_large_swap_hours", fig))
    with PdfPages(folder / "structure_analysis.pdf") as pdf:
        for name, figure in figures:
            figure.savefig(folder / f"{name}.png", dpi=200)
            figure.savefig(folder / f"{name}.svg")
            pdf.savefig(figure)
            plt.close(figure)
    outputs = ["volume_drivers.json", "trade_structure.json", "hourly.csv", "structure_analysis.pdf"]
    outputs += [name + extension for name, _ in figures for extension in (".png", ".svg")]
    manifest = {"period_a": drivers["period_a"], "period_b": drivers["period_b"], "source_refs": drivers["source_refs"],
                "source_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in (ROOT / "onchain_agent").glob("*.py")},
                "artifact_sha256": {name: sha256(folder / name) for name in outputs},
                "scope": "Historical descriptive analysis only; no forecast or model fitting."}
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--a-day", required=True)
    parser.add_argument("--b-day", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()
    print(export(args.a_day, args.b_day, args.output))
