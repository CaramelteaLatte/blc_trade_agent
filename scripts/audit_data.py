#!/usr/bin/env python3
"""Validate raw snapshots and recompute metrics offline, without processed inputs."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

# Support both `python scripts/audit_data.py` and importing the audit function.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from onchain_agent.data_tools import Dataset, DataError, summarize
from onchain_agent.raw_data import SWAP, MINT, BURN, TOKEN0_SCALE


def audit(data_dir):
    dataset = Dataset(Path(data_dir))
    dates = dataset.get_data_coverage()["available_dates"]
    days, failures, notes = [], [], []
    topics = Counter()
    for day in dates:
        try:
            dataset.get_daily_metrics(day)
        except (ValueError, OSError) as exc:
            failures.append(str(exc))
            continue
        row = dataset.days[day]
        days.append({key: value for key, value in row.items() if not key.startswith("_")})
        topics.update(row["topic_counts"])
        if row["actual_file_bytes"] != row["fetch_status_bytes"]:
            notes.append(f"{day}: fetch bytes match LF-normalized size; hashes use original bytes.")
    if not dates:
        failures.append("No raw snapshots found in data/raw/.")
    valid_dates = [row["date_utc"] for row in days]
    try:
        # Includes duplicate checks across days and adjacent block-range checks.
        dataset._evidence(valid_dates)
    except (DataError, OSError) as exc:
        failures.append(str(exc))
    return {
        "scope": "Offline raw/status consistency only; no independent RPC/source-completeness verification. Processed files are not read.",
        "assumptions": {"token0": "USDC", "token0_decimals": 6,
                        "metadata_source": "Configured pool convention; contract metadata not independently fetched.",
                        "large_trade_comparison": ">=", "large_trade_threshold_usdc": "100000",
                        "decimal_precision": 28},
        "all_checks_passed": not failures,
        "totals": {"days": len(days), **summarize(days)},
        "totals_scope": "Validated days only; do not use totals if all_checks_passed is false.",
        "available_dates": dates, "topic_counts": dict(topics),
        "days": days, "notes": notes, "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    parser.add_argument("--output", type=Path, help="Optional JSON report path; original inputs are never rewritten")
    args = parser.parse_args()
    result = audit(args.data_dir)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("all_checks_passed", "totals", "failures")},
                     ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["all_checks_passed"] else 1)


if __name__ == "__main__":
    main()
