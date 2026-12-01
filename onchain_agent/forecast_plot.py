"""English presentation charts for the entire frozen forecast test, without refits."""

import csv
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from .data_tools import sha256
from .forecasting import MODEL_ROOT, load_plan, load_bundle, verify_evaluation


def export(folder=None):
    folder = Path(folder or MODEL_ROOT / load_plan()["version"])
    bundle, _ = load_bundle(folder)
    verify_evaluation(folder / "evaluation")
    summary = json.loads((folder / "evaluation/summary.json").read_text())
    with (folder / "evaluation/predictions.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    output = folder / "presentation"
    output.mkdir(exist_ok=True)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    from matplotlib.backends.backend_pdf import PdfPages
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12, "text.color": "#203751",
                         "axes.spines.top": False, "axes.spines.right": False, "svg.fonttype": "none"})
    navy, blue, orange, teal = "#203751", "#559FD5", "#D98A32", "#168D88"
    figures = []
    def canvas(title, subtitle):
        fig = plt.figure(figsize=(16, 9), facecolor="white")
        fig.text(.07, .94, title, fontsize=25, weight="bold", va="top")
        fig.text(.07, .87, subtitle, fontsize=13)
        fig.text(.07, .07, "November 1–20, 2026 (UTC) | 480 held-out hours | One USDC/WETH pool | Historical replay", fontsize=11)
        fig.text(.07, .04, "Model choice and calibration frozen before test scoring. Local consistency checked; independent chain verification pending.", fontsize=10, color="#61738A")
        return fig

    selected = summary["targets"]["volatility"]["selected_id"]
    score = summary["targets"]["volatility"]["scores"][selected]
    fig = canvas("Next-hour volatility: prediction and uncertainty", f"Selected on validation: {selected} | Test MAE: {score['mae_bps']:.2f} bps | Actual coverage: {score['interval_coverage']:.2%} (target: 90%)")
    ax = fig.add_axes([.08, .22, .85, .56])
    times = [datetime.fromisoformat(r["decision_utc"]) for r in rows]
    ys = lambda key: np.asarray([float(r[key]) for r in rows])
    ax.fill_between(times, ys("volatility_lower_bps"), ys("volatility_upper_bps"), color=blue, alpha=.22, label="Calibrated interval (nominal 90%)")
    ax.plot(times, ys("volatility_actual_bps"), color=navy, linewidth=1, label="Realized next-hour volatility")
    ax.plot(times, ys("volatility_prediction_bps"), color=orange, linewidth=1.1, label="Frozen model prediction")
    ax.set_ylabel("Realized volatility (bps, not annualized)")
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("Nov %d"))
    ax.legend(frameon=False, loc="upper left", fontsize=10)
    fig.text(.08, .13, "The full test period is shown. Misses outside the interval are retained; nominal coverage is not a guarantee.", fontsize=12)
    figures.append(("01_volatility_forecast", fig))

    data = summary["targets"]["volatility"]
    keys = ["baseline/training_mean", "baseline/persistence", data["group_winners"]["common"], data["group_winners"]["combined"]]
    keys += [data["group_winners"][name] for name in bundle["plan"]["feature_groups"] if name.startswith("without_")]
    labels = ["Training mean", "Persistence", "Common features [selected]", "All interactions", "Without flow × large share", "Without intensity × RV", "Without liquidity × large share"]
    fig = canvas("Do feature combinations improve volatility forecasts?", "Candidate selection used October validation. Ablations keep the combined model's estimator configuration.")
    ax = fig.add_axes([.30, .24, .60, .54])
    values = [data["scores"][key]["mae_bps"] for key in keys]
    ax.barh(labels, values, color=[teal if key == selected else blue for key in keys], height=.65)
    ax.invert_yaxis()
    ax.set_xlim(0, max(values) * 1.15)
    ax.set_xlabel("Test mean absolute error (bps; lower is better)")
    for i, value in enumerate(values):
        ax.text(value + .2, i, f"{value:.3f}", va="center")
    fig.text(.08, .14, "Interaction differences are small; no significance claim. The slightly better test model does not replace the preselected model.", fontsize=11)
    figures.append(("02_features_and_ablations", fig))

    selected_scores = [summary["targets"][target]["scores"][summary["targets"][target]["selected_id"]] for target in ("volatility", "return")]
    fig = canvas("Prediction intervals: calibration target vs held-out coverage", "A 90% calibration target is not a 90% success probability for an individual forecast.")
    ax = fig.add_axes([.12, .25, .38, .50])
    coverage = [r["interval_coverage"] * 100 for r in selected_scores]
    ax.bar(["Volatility", "Return"], coverage, color=[teal, blue], width=.5)
    ax.axhline(90, color=orange, linestyle="--", label="90% target")
    ax.set_ylim(0, 106)
    ax.set_ylabel("Empirical test coverage (%)")
    ax.legend(frameon=False, loc="upper left")
    for index, value in enumerate(coverage):
        ax.text(index, value + 1, f"{value:.2f}%", ha="center", fontsize=16)
    fig.text(.58, .69, "Interval width matters too", fontsize=19, weight="bold")
    fig.text(.58, .60, f"Volatility: {selected_scores[0]['mean_interval_width_bps']:.2f} bps\nReturn: {selected_scores[1]['mean_interval_width_bps']:.2f} bps", fontsize=17, linespacing=1.7)
    fig.text(.58, .37, "Both intervals under-cover on this test.\nTemporal dependence and regime changes\nlimit confidence in deployment.\nNo recalibration on this test was performed.", fontsize=14, linespacing=1.6)
    figures.append(("03_interval_reliability", fig))

    strategy = summary["strategy"]
    fig = canvas("ETH research signals: evidence can support abstention", f"Selected return predictor: {summary['targets']['return']['selected_id']} | Long-only illustration; no live orders")
    counts = summary["signal_counts"]
    ax = fig.add_axes([.10, .28, .40, .47])
    ax.bar(["Buy", "Sell", "Observe"], [counts.get(k, 0) for k in ("buy", "sell", "observe")], color=[teal, orange, blue])
    ax.set_ylim(0, len(rows) * 1.15)
    ax.set_ylabel("Forecast hours")
    for i, key in enumerate(("buy", "sell", "observe")):
        ax.text(i, counts.get(key, 0) + 5, str(counts.get(key, 0)), ha="center", fontsize=17)
    fig.text(.58, .71, "Costs and rule fixed before testing", fontsize=18, weight="bold")
    costs = summary["trade_assumptions"]
    fig.text(.58, .62, f"Per side: fee {costs['fee_bps_per_side']:g} + slippage {costs['slippage_bps_per_side']:g}\n+ gas {costs['gas_bps_per_side']:g} bps (assumed)", fontsize=15, linespacing=1.5)
    fig.text(.58, .48, f"Executed proxy trades: {strategy['trades']}\nNet strategy return: {strategy['net_return_pct']:.2f}%", fontsize=17, linespacing=1.5)
    fig.text(.58, .30, "No trades is not evidence of predictive profit.\nSignals require the return interval to clear\nround-trip costs plus a 5 bps buffer.", fontsize=14, linespacing=1.5)
    figures.append(("04_research_signals", fig))
    with PdfPages(output / "forecast_results.pdf") as pdf:
        for name, fig in figures:
            fig.savefig(output / (name + ".png"), dpi=200)
            fig.savefig(output / (name + ".svg"))
            pdf.savefig(fig)
            plt.close(fig)
    files = [name + ext for name, _ in figures for ext in (".png", ".svg")] + ["forecast_results.pdf"]
    manifest = {"bundle_sha256": sha256(folder / "bundle.json"), "evaluation_manifest_sha256": sha256(folder / "evaluation/manifest.json"),
                "plot_source_sha256": sha256(Path(__file__)), "artifact_sha256": {name: sha256(output / name) for name in files}}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return output


if __name__ == "__main__":
    print(export())
