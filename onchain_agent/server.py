"""MCP tools for historical snapshots, on-demand RPC collection and research memory."""

import json
import os
import threading
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from .data_tools import Dataset, ROOT
from .data_quality import rpc_quality
from .memory import Memory
from . import live_data
from .progress import record_progress, safe_message
from . import research, research_questions

mcp = MCPServer("onchain", instructions="Use the onchain-research skill. Read dynamic local_raw_coverage from read_memory or get_data_coverage. For historical dates use local raw tools first; get_period_metrics returns daily and aggregate metrics for a UTC [start,end) range. Explicit dates default to UTC unless the user specifies a timezone. For current/recent data or explicit refresh use live tools. Never substitute snapshots for requested live data. Read data_quality in metric tool results: explain missing/invalid periods and suggested actions. forecast_use=blocked forbids a forecast from these inputs; not_assessed is not approval or confidence. Volatility does not predict return direction or justify an ETH buy/sell signal.")
_log_lock = threading.Lock()


@lru_cache(maxsize=1)
def dataset() -> Dataset:
    return Dataset()


def record(name: str, arguments: dict, result: dict) -> dict:
    target = os.environ.get("RESEARCH_TOOL_LOG")
    if target:
        line = json.dumps({"tool": name, "arguments": arguments, "result": result,
                           "at_utc": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False) + "\n"
        with _log_lock:
            with Path(target).open("a", encoding="utf-8") as stream:
                stream.write(line)
    return result


def invoke(name: str, arguments: dict) -> dict:
    try:
        result = getattr(dataset(), name)(**arguments)
    except (ValueError, OSError) as exc:
        result = {"status": "unavailable", "data_mode": "local_raw", "reason": str(exc),
                  "facts": [], "source_refs": [],
                  "data_quality": dataset().failure_quality(name, arguments, exc)}
    return record(name, arguments, result)


@mcp.tool()
def get_data_coverage() -> dict:
    """List local raw UTC dates and missing fetch status files. Inventory only; queried days are validated on demand."""
    return invoke("get_data_coverage", {})


@mcp.tool()
def get_data_quality(start: str, end: str) -> dict:
    """Inspect raw coverage and consistency for UTC [start,end), at most 366 days. No forecast; not_assessed is not model approval. No RPC."""
    return invoke("get_data_quality", {"start": start, "end": end})


@mcp.tool()
def get_trade_structure(start: str, end: str, top_k: int = 3) -> dict:
    """Analyze 1–31 UTC days: trade-size distribution, signed buy/sell flow, all large swaps and their top 1–6 date-hour bins. Compares large and ordinary volume concentration. End exclusive. No RPC or predictions."""
    return invoke("get_trade_structure", {"start": start, "end": end, "top_k": top_k})


@mcp.tool()
def compare_volume_drivers(a_start: str, a_end: str, b_start: str, b_end: str) -> dict:
    """Explain volume change B minus A using exact raw totals: symmetric count/mean-size contributions plus trade-size-bin contributions. UTC [start,end), each <=31 days. Statistical composition, not causal proof."""
    return invoke("compare_volume_drivers", {"a_start": a_start, "a_end": a_end, "b_start": b_start, "b_end": b_end})


@mcp.tool()
def get_daily_metrics(day: str) -> dict:
    """Compute one UTC day's metrics directly from local raw logs. day: YYYY-MM-DD. Check dynamic local coverage; no RPC or processed inputs."""
    return invoke("get_daily_metrics", {"day": day})


@mcp.tool()
def get_period_metrics(start: str, end: str) -> dict:
    """Compute local raw metrics and daily rows for a complete UTC [start,end) range, dates YYYY-MM-DD. To include Oct 3 through Oct 26 use start=2026-10-03, end=2026-10-27. Missing/invalid days return unavailable, never silent partial totals. No RPC."""
    return invoke("get_period_metrics", {"start": start, "end": end})


@mcp.tool()
def compare_periods(a_start: str, a_end: str, b_start: str, b_end: str) -> dict:
    """Compare two UTC periods [start, end), dates YYYY-MM-DD. Ratios use aggregate counts. Changes are B minus A."""
    return invoke("compare_periods", {"a_start": a_start, "a_end": a_end, "b_start": b_start, "b_end": b_end})


@mcp.tool()
def get_large_trades(day: str, limit: int = 5) -> dict:
    """Get 1–5 largest audited swaps with transaction/log references. Equal amounts sort by block and log index."""
    return invoke("get_large_trades", {"day": day, "limit": limit})


def invoke_live(name: str, arguments: dict) -> dict:
    try:
        result = getattr(live_data, name)(**arguments, progress=record_progress)
    except ValueError as exc:
        result = {"status": "unavailable", "data_mode": "on_demand_rpc", "reason": str(exc),
                  "facts": [], "source_refs": [], "collection_complete": False,
                  "data_quality": getattr(exc, "data_quality", None) or rpc_quality(
                      {"finality": arguments.get("finality"), "request_arguments": arguments},
                      error_code=getattr(exc, "code", "rpc_failure"), error_message=str(exc))}
    return record(name, arguments, result)


@mcp.tool()
def get_live_metrics(lookback_minutes: int = 60, finality: str = "latest") -> dict:
    """Fetch fresh Ethereum pool logs now for the last 1–1440 minutes ending at the selected chain head. Returns metrics, top 5 swaps, cutoff and saved evidence. finality: latest (provisional) or finalized (delayed). May take up to 180 seconds."""
    return invoke_live("get_live_metrics", {"lookback_minutes": lookback_minutes, "finality": finality})


@mcp.tool()
def get_live_day_metrics(day: str, timezone: str = "UTC", finality: str = "latest") -> dict:
    """Fetch pool logs via RPC for YYYY-MM-DD in UTC or Asia/Shanghai. A current day is partial and explicitly marked; future dates are unavailable. Returns daily metrics and top 5 swaps. May take up to 180 seconds."""
    return invoke_live("get_live_day_metrics", {"day": day, "timezone": timezone, "finality": finality})


@mcp.tool()
def get_volatility_study() -> dict:
    """Recompute the fixed historical pilot: do concentrated large swaps precede higher next-hour volatility? Uses audited October 1–10 2026 snapshots, first-six-day training and later-four-day holdout, five-minute pool prices, baseline forecasts and bootstrap intervals. No live forecast, price-direction guarantee or trading PnL backtest."""
    try:
        result = research.get_volatility_study()
    except ValueError as exc:
        result = {"status": "unavailable", "data_mode": "historical_research", "study_complete": False,
                  "reason": str(exc), "facts": [], "source_refs": []}
    return record("get_volatility_study", {}, result)


@mcp.tool()
def get_research_questions() -> dict:
    """Recompute seven exploratory questions on Oct 1–10 snapshots: large-swap count versus volume share, signed buy/sell flow, daily activity peaks, same/next-hour return correlations, and three next-hour volatility signals (high volume, absolute flow imbalance, large-volume share). Training-only thresholds and fits, common test hours, baseline errors and approximate multiplicity-adjusted intervals. No RPC, live forecast or PnL."""
    try:
        result = research_questions.get_research_questions()
    except ValueError as exc:
        result = {"status": "unavailable", "data_mode": "historical_research", "study_complete": False,
                  "reason": str(exc), "facts": [], "source_refs": []}
    return record("get_research_questions", {}, result)


@mcp.tool()
def get_forecast_study() -> dict:
    """Read the frozen 81-day model experiment's November holdout scores, calibrated interval coverage and assumed-cost backtest. Never trains/refits or opens an unevaluated test. Different from the original ten-day pilot."""
    try:
        from .forecasting import get_study
        result = get_study()
    except (ValueError, OSError, ImportError) as exc:
        result = {"status": "unavailable", "data_mode": "forecast_evaluation", "study_complete": False,
                  "reason": str(exc), "facts": [], "source_refs": []}
    return record("get_forecast_study", {}, result)


@mcp.tool()
def get_eth_forecast(as_of: str) -> dict:
    """Historical replay at an explicit timezone-aware whole hour after model calibration. Uses only preceding 24h inputs, no future labels, no test scores, no fitting/RPC. Returns one-hour volatility/return point estimates, intervals and buy/sell/observe research signal under stated costs. Missing/stale inputs return unavailable; never relabel an old replay as now."""
    try:
        from .forecasting import forecast_at
        result = forecast_at(as_of)
    except (ValueError, OSError, ImportError) as exc:
        result = {"status": "unavailable", "data_mode": "historical_forecast", "forecast_complete": False,
                  "as_of_requested": as_of, "research_signal": "unavailable", "reason": str(exc),
                  "facts": [], "source_refs": []}
    return record("get_eth_forecast", {"as_of": as_of}, result)


@mcp.tool()
def get_live_eth_forecast(mode: str = "rolling") -> dict:
    """Default rolling: at any time collect fresh 25h inputs and estimate the 60 minutes after the latest chain cutoff. Returns volatility/return estimates, reference intervals, research signal, recent-market context and input quality. Frozen hourly model reused experimentally; rolling accuracy/coverage not independently validated. mode='hourly' retains the original UTC-boundary experiment. May take up to 600 seconds; no orders."""
    try:
        if mode == "rolling":
            from .rolling_forecasting import issue_rolling
            result = issue_rolling(progress=record_progress)
        elif mode == "hourly":
            from .online_forecasting import issue_live
            result = issue_live(progress=record_progress)
            result["forecast_mode"] = "hourly"
        else:
            raise ValueError("Forecast mode must be rolling or hourly.")
    except Exception as exc:
        # Keep unexpected tool failures in the evidence log too. MCP otherwise
        # replaces the cause with a generic error and bypasses record().
        result = {"status": "unavailable", "data_mode": "prospective_forecast", "forecast_complete": False,
                  "reason": safe_message(str(exc)), "error_type": type(exc).__name__,
                  "research_signal": "unavailable", "facts": [], "source_refs": []}
    if result.get("status") != "ok":
        result["reason"] = safe_message(result.get("reason", "Live forecast unavailable."))
        record_progress("实时预测状态：" + result["status"] + "；" + result["reason"])
    return record("get_live_eth_forecast", {"mode": mode}, result)


@mcp.tool()
def get_online_forecast_status(limit: int = 24, mode: str = "rolling") -> dict:
    """Read saved rolling forecasts/scores by default; mode='hourly' reads the separate original experiment. Up to 168 records; no RPC. Use only for record/scoring questions, not as a substitute for a current forecast. Pending and a few scores do not validate accuracy or coverage."""
    try:
        if mode == "rolling":
            from .rolling_forecasting import rolling_status
            result = rolling_status(limit=limit)
        elif mode == "hourly":
            from .online_forecasting import online_status
            result = online_status(limit=limit)
            result["forecast_mode"] = "hourly"
        else:
            raise ValueError("Forecast mode must be rolling or hourly.")
    except (ValueError, OSError, ImportError) as exc:
        result = {"status": "unavailable", "data_mode": "online_evaluation", "study_complete": False,
                  "reason": str(exc), "facts": [], "source_refs": []}
    return record("get_online_forecast_status", {"limit": limit, "mode": mode}, result)


@mcp.tool()
def read_memory(query: str = "", limit: int = 3) -> dict:
    """Read project definitions and prior research notes. Re-query data tools before using past numerical claims."""
    if os.environ.get("RESEARCH_READ_NOTES", "1") == "0":
        limit = 0
    memory = Memory(Path(os.environ.get("RESEARCH_MEMORY_DB", str(ROOT / ".dsh/state/research.sqlite3"))))
    result = memory.read(query, limit)
    result["project"]["local_raw_coverage"] = dataset().get_data_coverage()
    return record("read_memory", {"query": query, "limit": limit}, result)


if __name__ == "__main__":
    mcp.run(transport="stdio")
