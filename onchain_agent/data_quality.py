"""Evidence-based input diagnostics, not a model confidence score.

Empty log ranges are valid. Only file inventories, validated snapshots and RPC
request ledgers establish coverage; silence between events establishes nothing.
"""

from datetime import date, datetime, timedelta, timezone


def issue(code, message):
    actions = {
        "missing_raw": "Supply the requested raw snapshot and its collection status, or collect the missing period.",
        "missing_fetch_status": "Recover the original collection ledger; do not fabricate a complete flag.",
        "incomplete_collection": "Finish or repeat collection, then validate the complete snapshot.",
        "inputs_changed": "Start a new analysis and validate the updated files.",
        "block_range_gap_or_overlap": "Check adjacent collection bounds and refill or deduplicate before aggregation.",
        "rpc_rate_limit": "Retry with lower concurrency and backoff.",
        "rpc_connection_error": "Check connectivity and retry the unconfirmed ranges.",
        "chain_reorganization": "Discard the affected snapshot and recollect against a stable chain anchor.",
        "partial_day": "Use only the elapsed interval; wait for the day to finish before reporting full-day totals.",
    }
    return {"code": code, "message": message,
            "suggested_action": actions.get(code, "Inspect the source and collection evidence, repair, then revalidate.")}


def _forecast(blocked):
    return {"status": "blocked" if blocked else "not_assessed",
            "reason": ("Requested inputs are missing, invalid, or unverified after a failure. Do not issue a forecast from this result."
                       if blocked else
                       "Passing collection checks does not validate a forecast. Model-specific lookback coverage, price features, data age and calibration must still be checked.")}


def _day_period(day):
    return {"start_inclusive": day, "end_exclusive": (date.fromisoformat(day) + timedelta(days=1)).isoformat()}


def local_quality(periods, refs, *, missing=None, invalid=None, issues=None,
                  aggregate_valid=True, assessed=True):
    missing, invalid, issues = missing or [], invalid or [], issues or []
    dates = sorted({ref["date_utc"] for ref in refs if "date_utc" in ref})
    blocked = not assessed or not aggregate_valid or bool(missing or invalid or issues)
    coverage = ("unknown" if not assessed else "complete" if not blocked else
                "partial" if dates else "unavailable")
    return {
        "schema_version": 1, "source": "local_raw",
        "coverage": {"status": coverage, "basis": "Collector declarations plus local consistency checks; no independent chain verification.",
                     "requested_periods_utc": periods,
                     "usable_periods_utc": [_day_period(day) for day in dates] if aggregate_valid else [],
                     "locally_validated_dates_utc": dates, "missing_dates_utc": sorted(set(missing)),
                     "invalid_dates_utc": sorted(set(invalid))},
        "integrity": {"status": "failed" if invalid or not aggregate_valid else "passed" if dates else "not_checked",
                      "checks": ["raw/status counts and hashes", "pool and UTC bounds", "log identity and order",
                                 "adjacent-day block ranges", "cross-day duplicates"] if assessed else []},
        "provenance": {"independent_chain_verification": False, "finality": None,
                       "chain_head_utc": None, "freshness": "historical_snapshot; not a current trading signal"},
        "issues": issues, "forecast_use": _forecast(blocked),
    }


def merged_ranges(ranges):
    result = []
    for first, last in sorted(ranges):
        if first > last:
            continue
        if result and first <= result[-1][1] + 1:
            result[-1][1] = max(last, result[-1][1])
        else:
            result.append([first, last])
    return result


def unconfirmed_ranges(bounds, completed):
    """Complement of acknowledged ranges, not an estimate from event timestamps."""
    if bounds is None:
        return None
    first, last = bounds
    result, cursor = [], first
    for a, b in merged_ranges(completed):
        if b < first or a > last:
            continue
        if a > cursor:
            result.append([cursor, a - 1])
        cursor = max(cursor, b + 1)
    if cursor <= last:
        result.append([cursor, last])
    return result


def rpc_quality(status=None, *, error_code=None, error_message=None):
    status = status or {}
    complete = status.get("collection_complete") is True
    bounds = status.get("requested_blocks")
    completed = merged_ranges(status.get("completed_block_ranges", []))
    window_complete = status.get("window_complete")
    partial_day = complete and window_complete is False
    issues = [issue(error_code or "rpc_failure", error_message)] if error_message else []
    if partial_day:
        issues.append(issue("partial_day", "Collection succeeded for the elapsed window, but the requested calendar day has not ended at the selected head."))
    anchor = status.get("anchor")
    integrity_failed = error_code in {"chain_reorganization", "invalid_rpc_data", "conflicting_logs"}
    return {
        "schema_version": 1, "source": "on_demand_rpc",
        "coverage": {
            "status": ("complete" if complete and window_complete else "partial" if complete or completed else
                       "unavailable" if bounds is not None else "unknown"),
            "basis": "Successfully stored RPC query ranges; empty responses count as covered. One provider, not independent proof.",
            "requested_periods_utc": [status["requested_period_utc"]] if status.get("requested_period_utc") else [],
            "requested_parameters": status.get("request_arguments"),
            "usable_periods_utc": [status["period_utc"]] if complete else [],
            "requested_blocks": bounds, "completed_block_ranges": completed,
            "unconfirmed_block_ranges": unconfirmed_ranges(bounds, completed),
            "collection_complete": complete, "window_complete": window_complete,
            "note": "Completed ranges describe stored responses only; no partial metrics or forecasts are released after a failure."},
        "integrity": {"status": "passed" if complete else "failed" if integrity_failed else "not_checked",
                      "checks": ["pool metadata", "log metadata and bounds", "duplicates", "Swap ABI", "anchor hash recheck"] if complete else []},
        "provenance": {"independent_chain_verification": False,
                       "collection_id": status.get("collection_id"),
                       "requested_finality": status.get("finality"),
                       "finality": status.get("finality") if complete else None,
                       "chain_head_utc": datetime.fromtimestamp(anchor["timestamp"], timezone.utc).isoformat() if anchor else None,
                       "freshness": "Requires model-specific cutoff and data-age checks."},
        "issues": issues, "forecast_use": _forecast(not complete),
    }
