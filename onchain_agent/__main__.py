"""CLI for local tools, a runtime check, and live research runs."""

import argparse
import json
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

from .data_tools import Dataset


def main() -> int:
    parser = argparse.ArgumentParser(description="On-chain research agent using GPT-6.1 Sol and local evidence tools")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Run a research question (default: DeepSeek Harness + configured API gateway)")
    run.add_argument("question", nargs="?")
    run.add_argument("--no-memory", action="store_true", help="Do not read or write previous research notes")
    run.add_argument("--no-self-review", action="store_true", help="Disable host follow-up queries for a baseline comparison")
    run.add_argument("--reasoning", choices=["low", "medium", "high"], default="medium")
    run.add_argument("--no-thinking", action="store_true", help="Hide public reasoning summaries (Harness backend); keep tool progress")
    run.add_argument("--backend", choices=["codex", "harness"], default="harness",
                     help="codex: saved ChatGPT login; harness: OPENAI_API_KEY / Responses API")
    doctor = commands.add_parser("doctor", help="Check API configuration; does not call the model")
    doctor.add_argument("--harness", action="store_true", help="Also start and close the actual Harness runtime")
    doctor.add_argument("--catalog", action="store_true", help="Check API credentials and model ID using the gateway /models endpoint")
    doctor.add_argument("--codex", action="store_true", help="Also check the optional Codex subscription backend")
    query = commands.add_parser("query", help="Run a deterministic data tool without a model")
    query.add_argument("tool", choices=["get_data_coverage", "get_data_quality", "get_daily_metrics", "get_period_metrics", "compare_periods", "get_large_trades", "get_trade_structure", "compare_volume_drivers"])
    query.add_argument("arguments", help="Tool arguments as a JSON object")
    quality = commands.add_parser("quality", help="Inspect local raw coverage/integrity without LLM or RPC (no forecast)")
    quality.add_argument("--start", required=True, help="First UTC date, YYYY-MM-DD")
    quality.add_argument("--end", required=True, help="Exclusive end UTC date, YYYY-MM-DD")
    ingest = commands.add_parser("import-raw", help="Validate and copy raw/status pairs into data/raw; never overwrite conflicting files")
    ingest.add_argument("sources", nargs="+", help="Directories containing events_*.ndjson and matching fetch_status files")
    commands.add_parser("evaluate", help="Run the fixed offline tool cases (no model API)")
    study = commands.add_parser("research", help="Run the historical large-swap / next-hour volatility study without an LLM")
    study.add_argument("--plot", action="store_true", help="Also export PNG/SVG figures (requirements-research.txt)")
    commands.add_parser("questions", help="Run seven expanded historical research questions without an LLM or RPC")
    fit = commands.add_parser("train-forecast", help="Train/validate/calibrate then freeze models without opening the November test")
    fit.add_argument("--output")
    score = commands.add_parser("evaluate-forecast", help="Evaluate frozen models on the reserved test period; never refit")
    score.add_argument("--model-dir")
    forecast = commands.add_parser("forecast", help="Replay a frozen forecast at a past hourly timestamp; not a current-market recommendation")
    forecast.add_argument("--as-of", required=True, help="Explicit timezone-aware whole hour, e.g. 2026-11-12T12:00:00Z")
    forecast.add_argument("--model-dir")
    online_live = commands.add_parser("forecast-live", help="Fresh next-60-minute rolling research forecast; --mode hourly retains the UTC-boundary experiment")
    online_live.add_argument("--mode", choices=["rolling", "hourly"], default="rolling")
    online_score = commands.add_parser("score-forecasts", help="Score issued predictions after outcome end and finalization; never refit")
    online_score.add_argument("--limit", type=int, default=24)
    online_score.add_argument("--mode", choices=["rolling", "hourly"], default="rolling")
    online_status = commands.add_parser("forecast-status", help="Read prospective forecasts, pending outcomes and scores without RPC")
    online_status.add_argument("--limit", type=int, default=24)
    online_status.add_argument("--mode", choices=["rolling", "hourly"], default="rolling")
    watch = commands.add_parser("watch-forecasts", help="Bounded foreground hourly publication and outcome scoring; Ctrl-C stops")
    watch.add_argument("--duration-minutes", type=int, default=75)
    watch.add_argument("--poll-seconds", type=int, default=30)
    watch.add_argument("--stop-after-scores", type=int, default=0, help="Stop after this many saved real RPC scores exist; 0 uses only the duration bound")
    live = commands.add_parser("live", help="Collect fresh pool data via RPC without calling a model")
    window = live.add_mutually_exclusive_group()
    window.add_argument("--minutes", type=int, default=60, help="Look back 1–1440 minutes from chain head")
    window.add_argument("--day", help="YYYY-MM-DD, defaults to a UTC calendar day")
    live.add_argument("--timezone", choices=["UTC", "Asia/Shanghai"], default="UTC")
    live.add_argument("--finality", choices=["latest", "finalized"], default="latest")
    args = parser.parse_args()
    try:
        if args.command == "query":
            arguments = json.loads(args.arguments)
            if not isinstance(arguments, dict):
                raise ValueError("Tool arguments must be a JSON object.")
            print(json.dumps(getattr(Dataset(), args.tool)(**arguments), ensure_ascii=False, indent=2))
        elif args.command == "quality":
            result = Dataset().get_data_quality(args.start, args.end)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["status"] == "ok" else 1
        elif args.command == "import-raw":
            from .import_raw import import_raw
            print(json.dumps(import_raw(args.sources), ensure_ascii=False, indent=2))
        elif args.command == "doctor":
            from .api_config import ApiSettings, check_model_catalog
            from .runtime import make_harness
            settings = ApiSettings.from_environment()
            result = {**settings.public_dict(), "default_backend": "harness",
                      "harness_sdk_version": version("deepseek-harness-sdk"), "python": sys.version.split()[0]}
            from .rpc import rpc_configuration_status
            result["ethereum_rpc"] = rpc_configuration_status()
            if args.codex:
                from .codex_backend import codex_status
                result["codex"] = codex_status()
            if args.catalog:
                result["catalog"] = check_model_catalog(settings)
            if args.harness:
                with tempfile.TemporaryDirectory(prefix="onchain-runtime-check-") as folder:
                    with make_harness(Path(folder), use_memory=False, settings=settings):
                        result["harness_startup"] = "passed"
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if settings.api_key and result.get("catalog", {}).get("model_available", True) else 2
        elif args.command == "evaluate":
            from .evaluate import evaluate_tools
            result = evaluate_tools()
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["passed"] else 1
        elif args.command == "research":
            from .research import run_study
            from .progress import ConsoleProgress
            with ConsoleProgress() as progress:
                result, directory = run_study(plot=args.plot, progress=progress.emit)
            print("\n".join(result["conclusions"]))
            print(json.dumps({"train_hours": result["train_hours"], "test_hours": result["test_hours"],
                              "test_groups": result["test_groups"], "prediction_scores": result["prediction_scores"],
                              "uncertainty": result["uncertainty"]}, ensure_ascii=False, indent=2))
            print(f"\nResearch report and evidence: {directory}")
        elif args.command == "questions":
            from .research_questions import run_questions
            from .progress import ConsoleProgress
            with ConsoleProgress() as progress:
                result, directory = run_questions(progress=progress.emit)
            print(json.dumps({"descriptive": result["descriptive"], "predictions": [
                {"id": q["id"], "mae_change_bps": q["mae_change_bps"], "conclusion": q["conclusion"]}
                for q in result["questions"]]}, ensure_ascii=False, indent=2))
            print(f"\nExpanded research report and evidence: {directory}")
        elif args.command in {"train-forecast", "evaluate-forecast", "forecast"}:
            from . import forecasting
            from .progress import ConsoleProgress
            if args.command == "forecast":
                result = forecasting.forecast_at(args.as_of, args.model_dir)
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0 if result["status"] == "ok" else 1
            with ConsoleProgress() as progress:
                if args.command == "train-forecast":
                    folder = forecasting.train(output=args.output, progress=progress.emit)
                    print(f"Frozen forecast model: {folder}")
                else:
                    result, folder = forecasting.evaluate(args.model_dir, progress=progress.emit)
                    print(json.dumps(result, ensure_ascii=False, indent=2))
                    print(f"Forecast test evidence: {folder}")
        elif args.command in {"forecast-live", "score-forecasts", "forecast-status", "watch-forecasts"}:
            from . import online_forecasting
            from . import rolling_forecasting
            from .progress import ConsoleProgress
            with ConsoleProgress() as progress:
                if args.command == "forecast-live":
                    issue = rolling_forecasting.issue_rolling if args.mode == "rolling" else online_forecasting.issue_live
                    result = issue(progress=progress.emit)
                elif args.command == "score-forecasts":
                    score = rolling_forecasting.score_rolling if args.mode == "rolling" else online_forecasting.score_due
                    result = score(limit=args.limit, progress=progress.emit)
                elif args.command == "forecast-status":
                    status = rolling_forecasting.rolling_status if args.mode == "rolling" else online_forecasting.online_status
                    result = status(limit=args.limit)
                else:
                    result = online_forecasting.watch(minutes=args.duration_minutes, poll_seconds=args.poll_seconds,
                                                      stop_after_scores=args.stop_after_scores, progress=progress.emit)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["status"] == "ok" else 2 if result["status"] == "waiting_for_boundary" else 1
        elif args.command == "live":
            from .live_data import get_live_metrics, get_live_day_metrics
            from .progress import ConsoleProgress
            with ConsoleProgress() as progress:
                result = (get_live_day_metrics(args.day, args.timezone, args.finality, progress.emit) if args.day
                          else get_live_metrics(args.minutes, args.finality, progress.emit))
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            from .runtime import DEMO_QUESTION, run_research
            from .progress import ConsoleProgress
            with ConsoleProgress() as progress:
                report, directory = run_research(args.question or DEMO_QUESTION, not args.no_memory, args.reasoning, args.backend, progress.emit, not args.no_thinking, not args.no_self_review)
            print(report["answer_markdown"])
            print(f"\nReport and tool evidence: {directory}")
        return 0
    except Exception as exc:
        import os
        message = str(exc)
        key = os.environ.get("OPENAI_API_KEY", "")
        if key:
            message = message.replace(key, "[REDACTED]")
        print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
