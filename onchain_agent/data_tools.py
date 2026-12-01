"""Compute historical metrics directly from locally validated raw snapshots."""

from __future__ import annotations

import hashlib
from datetime import date, timedelta
from decimal import Decimal, localcontext
from pathlib import Path

from .raw_data import DataError, POOL, load_day
from .data_quality import issue, local_quality

ROOT = Path(__file__).resolve().parents[1]
COUNT_FIELDS = ("event_count", "swap_count", "mint_count", "burn_count", "other_event_count",
                "large_trade_count", "unique_swap_transactions")
UNITS = {key: "events" for key in COUNT_FIELDS}
UNITS.update(unique_swap_transactions="transactions", usdc_volume="USDC",
             mean_swap_usdc="USDC/swap", large_trade_frequency="ratio",
             large_trade_percentage="percent")
DEFINITIONS = {
    "swap_count": "Number of Swap events, not unique transactions or users.",
    "usdc_volume": "Sum of abs(Swap.amount0_raw) / 1e6; assumes token0 is USDC with 6 decimals.",
    "mean_swap_usdc": "usdc_volume / swap_count; null if swap_count is zero.",
    "large_trade_count": "Number of swaps with USDC-side amount >= 100000 USDC.",
    "large_trade_frequency": "large_trade_count / swap_count; null for zero swaps.",
    "large_trade_percentage": "100 * large_trade_frequency.",
}
LIMITATIONS = [
    "Historical local raw snapshots; UTC calendar days. Local coverage is discovered from filenames, then validated on query; no live data.",
    "Local consistency checked; chain origin, completeness and token metadata not independently verified by RPC.",
    "Transaction size does not identify investors or establish causation or future returns.",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise DataError("Dates must use YYYY-MM-DD.") from exc
    if parsed.isoformat() != value:
        raise DataError("Dates must use YYYY-MM-DD.")
    return parsed


def decimal_text(value: Decimal) -> str:
    return format(value, "f")


def summarize(rows: list[dict]) -> dict:
    """Aggregate counts before computing ratios; never average daily ratios."""
    with localcontext() as context:
        context.prec = 28
        result = {key: sum(row[key] for row in rows) for key in COUNT_FIELDS}
        volume = sum((Decimal(row["usdc_volume"]) for row in rows), Decimal(0))
        result["usdc_volume"] = decimal_text(volume)
        swaps = result["swap_count"]
        ratio = Decimal(result["large_trade_count"]) / swaps if swaps else None
        result["mean_swap_usdc"] = decimal_text(volume / swaps) if swaps else None
        result["large_trade_frequency"] = decimal_text(ratio) if ratio is not None else None
        result["large_trade_percentage"] = decimal_text(ratio * 100) if ratio is not None else None
        return result


def facts_for(prefix: str, values: dict, evidence_ids: list[str]) -> list[dict]:
    return [{"id": f"{prefix}/{key}", "metric": key,
             "value": str(value) if value is not None else None,
             "unit": UNITS[key], "evidence_ids": evidence_ids}
            for key, value in values.items() if key in UNITS]


class Dataset:
    def __init__(self, data_dir: Path | None = None):
        self.root = (data_dir or ROOT / "data").resolve()
        # Load only requested days. A broken or newly added day cannot block
        # unrelated historical queries. No processed JSON/CSV is consulted.
        self.days = {}
        self.metadata = {}

    def get_data_coverage(self) -> dict:
        dates = []
        for path in sorted((self.root / "raw").glob("events_*.ndjson")):
            day = path.stem.removeprefix("events_")
            try:
                parse_date(day)
            except DataError:
                continue
            dates.append(day)
        return {"status": "ok", "data_mode": "local_raw", "timezone": "UTC", "pool": POOL,
                "available_dates": dates, "first_date": dates[0] if dates else None,
                "last_date": dates[-1] if dates else None,
                "missing_fetch_status_dates": [day for day in dates
                    if not (self.root / "raw" / f"fetch_status_{day}.json").is_file()],
                "validation": "File inventory only; raw logs and fetch status are checked for each queried day.",
                "facts": [], "source_refs": []}

    def _dates(self, start: str, end: str) -> list[str]:
        first, last = parse_date(start), parse_date(end)
        if not first < last:
            raise DataError("Period must be non-empty, with start < end (end is exclusive).")
        available = self.get_data_coverage()["available_dates"]
        if not available:
            raise DataError("Available UTC dates: none; add raw snapshots and fetch status files to data/raw/.")
        if first < parse_date(available[0]) or last > parse_date(available[-1]) + timedelta(days=1):
            raise DataError(f"Available UTC dates: {available[0]} through {available[-1]}; no live data.")
        dates = [(first + timedelta(days=i)).isoformat() for i in range((last - first).days)]
        missing = sorted(set(dates) - set(available))
        if missing:
            raise DataError("Requested period contains missing dates: " + ", ".join(missing)
                            + "; partial aggregates are not returned.")
        return dates

    def _evidence(self, days: list[str]) -> list[dict]:
        refs = []
        seen, transactions = set(), set()
        previous = None
        for day in days:
            raw = self.root / "raw" / f"events_{day}.ndjson"
            status = self.root / "raw" / f"fetch_status_{day}.json"
            if day not in self.days:
                self.days[day] = load_day(self.root, day)
                self.metadata[day] = self.days[day]
            row = self.days[day]
            digest = row["snapshot_sha256"]
            try:
                unchanged = sha256(raw) == digest and sha256(status) == row["fetch_status_sha256"]
            except OSError as exc:
                raise DataError(f"{day}: cannot read snapshot or fetch status: {exc}") from None
            if not unchanged:
                raise DataError(f"{day}: inputs changed after validation; start a new run and validate again.",
                                code="inputs_changed")
            if seen.intersection(row["_log_keys"]) or transactions.intersection(row["_swap_transactions"]):
                raise DataError(f"{day}: duplicate logs or transactions across UTC snapshots.", code="duplicate_log")
            seen.update(row["_log_keys"])
            transactions.update(row["_swap_transactions"])
            if previous and parse_date(day) == parse_date(previous["date_utc"]) + timedelta(days=1):
                if previous["requested_blocks"][1] + 1 != row["requested_blocks"][0]:
                    raise DataError(f"{day}: consecutive UTC days have a block-range gap or overlap.",
                                    code="block_range_gap_or_overlap")
            previous = row
            default_root = self.root == (ROOT / "data").resolve()
            refs.append({"id": f"snapshot:{day}", "file": f"data/raw/{raw.name}" if default_root else str(raw),
                         "sha256": digest, "date_utc": day,
                         "requested_blocks": row["requested_blocks"],
                         "fetch_status_file": f"data/raw/{status.name}" if default_root else str(status),
                         "fetch_status_sha256": row["fetch_status_sha256"],
                         "validation": "Local raw/status consistency; completeness declared by collector, not independently verified."})
        return refs

    def inspect_quality(self, periods: list[dict]) -> dict:
        """Inspect up to 366 unique requested UTC days, without partial market totals.

        Individually valid days remain visible when another day is absent.
        Cross-day conflicts invalidate their combined use. No RPC is performed.
        """
        dates = set()
        for period in periods:
            first, last = parse_date(period["start_inclusive"]), parse_date(period["end_exclusive"])
            if not 0 < (last - first).days <= 366:
                raise DataError("Quality inspection requires 1–366 UTC days per period.", code="invalid_request")
            dates.update((first + timedelta(days=i)).isoformat() for i in range((last - first).days))
        if not dates or len(dates) > 366:
            raise DataError("Quality inspection requires 1–366 unique UTC days.", code="invalid_request")
        missing, invalid, issues, refs, valid = [], [], [], [], []
        for day in sorted(dates):
            try:
                day_refs = self._evidence([day])
            except DataError as exc:
                (missing if exc.code == "missing_raw" else invalid).append(day)
                issues.append(issue(exc.code, str(exc)))
            else:
                valid.append(day)
                refs.extend(day_refs)
        aggregate_valid = True
        if valid:
            try:
                self._evidence(valid)
            except DataError as exc:
                aggregate_valid = False
                issues.append(issue(exc.code, str(exc)))
        quality = local_quality(periods, refs, missing=missing, invalid=invalid,
                                issues=issues, aggregate_valid=aggregate_valid)
        return {"status": "ok" if quality["coverage"]["status"] == "complete" else "unavailable",
                "data_mode": "local_raw", "pool": POOL, "data_quality": quality,
                "facts": [], "source_refs": refs}

    def get_data_quality(self, start: str, end: str) -> dict:
        """Deterministic CLI diagnostics; does not calculate a forecast or market facts."""
        return self.inspect_quality([{"start_inclusive": start, "end_exclusive": end}])

    def failure_quality(self, name: str, arguments: dict, error: Exception) -> dict:
        """Attach requested-scope diagnostics to an unavailable historical tool."""
        periods = []
        try:
            if name in {"get_daily_metrics", "get_large_trades"}:
                day = arguments["day"]
                periods = [{"start_inclusive": day, "end_exclusive": (parse_date(day) + timedelta(days=1)).isoformat()}]
            elif name in {"get_period_metrics", "get_trade_structure", "get_data_quality"}:
                periods = [{"start_inclusive": arguments["start"], "end_exclusive": arguments["end"]}]
            elif name in {"compare_periods", "compare_volume_drivers"}:
                periods = [{"start_inclusive": arguments[p + "_start"], "end_exclusive": arguments[p + "_end"]}
                           for p in ("a", "b")]
            else:
                raise DataError("No date scope for this request.")
            quality = self.inspect_quality(periods)["data_quality"]
        except (ValueError, OSError, KeyError, OverflowError):
            quality = local_quality(periods, [], assessed=False)
        # A failure never becomes eligible just because the diagnostic re-read
        # succeeded (e.g. a concurrent file replacement, or an invalid limit).
        quality["forecast_use"] = local_quality([], [], assessed=False)["forecast_use"]
        quality["issues"].append(issue(getattr(error, "code", "local_query_failed"), str(error)))
        return quality

    def get_trade_structure(self, start: str, end: str, top_k: int = 3) -> dict:
        from .trade_structure import get_trade_structure
        return get_trade_structure(start, end, top_k, self.root)

    def compare_volume_drivers(self, a_start: str, a_end: str, b_start: str, b_end: str) -> dict:
        from .trade_structure import compare_volume_drivers
        return compare_volume_drivers(a_start, a_end, b_start, b_end, self.root)

    def period(self, start: str, end: str) -> dict:
        days = self._dates(start, end)
        refs = self._evidence(days)
        values = summarize([self.days[day] for day in days])
        prefix = days[0] if len(days) == 1 else f"{start}..{end}"
        return {"status": "ok", "pool": POOL, "data_mode": "local_raw",
                "period_utc": {"start_inclusive": start, "end_exclusive": end},
                "metrics": values, "definitions": DEFINITIONS,
                "facts": facts_for(prefix, values, [ref["id"] for ref in refs]),
                "source_refs": refs, "limitations": LIMITATIONS,
                "data_quality": local_quality([{"start_inclusive": start, "end_exclusive": end}], refs)}

    def get_daily_metrics(self, day: str) -> dict:
        return self.period(day, (parse_date(day) + timedelta(days=1)).isoformat())

    def get_period_metrics(self, start: str, end: str) -> dict:
        """One UTC [start, end) query: aggregate metrics plus daily pattern evidence."""
        result = self.period(start, end)
        days = [ref["date_utc"] for ref in result["source_refs"]]
        result["daily_metrics"] = [{"date_utc": day, **summarize([self.days[day]])} for day in days]
        if len(days) > 1:
            for row in result["daily_metrics"]:
                day = row["date_utc"]
                result["facts"].extend(facts_for(day, row, [f"snapshot:{day}"]))
        return result

    def compare_periods(self, a_start: str, a_end: str, b_start: str, b_end: str) -> dict:
        a, b = self.period(a_start, a_end), self.period(b_start, b_end)
        refs = list({ref["id"]: ref for ref in a["source_refs"] + b["source_refs"]}.values())
        self._evidence(sorted(ref["date_utc"] for ref in refs))
        facts = a["facts"] + [fact for fact in b["facts"] if fact["id"] not in {x["id"] for x in a["facts"]}]
        changes = {}
        with localcontext() as context:
            context.prec = 28
            for key in ("swap_count", "usdc_volume", "mean_swap_usdc", "large_trade_frequency"):
                av, bv = a["metrics"][key], b["metrics"][key]
                delta = Decimal(str(bv)) - Decimal(str(av)) if av is not None and bv is not None else None
                pct = delta / Decimal(str(av)) * 100 if delta is not None and Decimal(str(av)) != 0 else None
                changes[key] = {"b_minus_a": decimal_text(delta) if delta is not None else None,
                                "relative_change_pct": decimal_text(pct) if pct is not None else None}
                for suffix, value, unit in (("b_minus_a", delta, UNITS[key]), ("relative_change_pct", pct, "percent")):
                    facts.append({"id": f"compare:{a_start}..{a_end}:{b_start}..{b_end}/{key}/{suffix}",
                                  "metric": key + "/" + suffix,
                                  "value": decimal_text(value) if value is not None else None,
                                  "unit": unit, "evidence_ids": [ref["id"] for ref in refs]})
        return {"status": "ok", "pool": POOL, "period_a": a["period_utc"], "period_b": b["period_utc"],
                "metrics_a": a["metrics"], "metrics_b": b["metrics"], "changes_b_vs_a": changes,
                "facts": facts, "source_refs": refs,
                "data_quality": local_quality([a["period_utc"], b["period_utc"]], refs),
                "definitions": {**DEFINITIONS, "relative_change_pct": "100 * (B - A) / A; null if A is zero."},
                "limitations": LIMITATIONS}

    def get_large_trades(self, day: str, limit: int = 5) -> dict:
        if type(limit) is not int or not 1 <= limit <= 5:
            raise DataError("limit must be an integer between 1 and 5.")
        self._dates(day, (parse_date(day) + timedelta(days=1)).isoformat())
        refs = self._evidence([day])
        trades = sorted(self.metadata[day]["largest_swap_evidence"],
                        key=lambda item: (-Decimal(item["usdc"]), item["block_number"], item["log_index"]))[:limit]
        facts = []
        for trade in trades:
            ref_id = f"log:{trade['transaction_hash']}:{trade['log_index']}"
            refs.append({"id": ref_id, **trade,
                         "transaction_url": f"https://etherscan.io/tx/{trade['transaction_hash']}",
                         "snapshot_id": f"snapshot:{day}"})
            facts.append({"id": f"{ref_id}/usdc", "metric": "swap_usdc", "value": trade["usdc"],
                          "unit": "USDC", "evidence_ids": [f"snapshot:{day}", ref_id]})
        return {"status": "ok", "pool": POOL, "date_utc": day, "trades": trades, "facts": facts,
                "source_refs": refs, "sort": "USDC descending, block ascending, log index ascending",
                "limitations": LIMITATIONS,
                "data_quality": local_quality([{"start_inclusive": day,
                    "end_exclusive": (parse_date(day) + timedelta(days=1)).isoformat()}], refs)}
