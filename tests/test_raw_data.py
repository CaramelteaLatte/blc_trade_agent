import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from onchain_agent.data_tools import Dataset, DataError
from onchain_agent.raw_data import POOL, SWAP, MINT, BURN
from onchain_agent.validation import validate_report
from scripts.audit_data import audit


def log(day, amount, block, index, tx=None, topic=SWAP):
    stamp = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) + 12
    return {"address": POOL, "topics": [topic, "0x" + "0" * 64, "0x" + "0" * 64],
            "data": "0x" + amount.to_bytes(32, "big", signed=True).hex() + "00" * 128,
            "blockNumber": hex(block), "transactionIndex": "0x0", "logIndex": hex(index),
            "blockTimestamp": hex(stamp), "transactionHash": "0x" + f"{tx or block:064x}",
            "removed": False}


def write_day(root, day, rows, first, last, **overrides):
    raw = root / "raw"
    raw.mkdir(exist_ok=True)
    content = b"".join((json.dumps(item) + "\n").encode() for item in rows)
    (raw / f"events_{day}.ndjson").write_bytes(content)
    status = {"date_utc": day, "pool": POOL, "complete": True, "first_block": first,
              "last_block": last, "last_completed_block": last, "logs": len(rows),
              "bytes": len(content), **overrides}
    (raw / f"fetch_status_{day}.json").write_text(json.dumps(status))


class RawDataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.day = "2026-10-11"
        self.logs = [log(self.day, 100000000000, 100, 0),
                     log(self.day, -100000001234, 100, 1),
                     log(self.day, 1, 101, 0),
                     log(self.day, 0, 101, 1, topic=MINT),
                     log(self.day, 0, 101, 2, topic=BURN),
                     log(self.day, 0, 101, 3, topic="other")]
        write_day(self.root, self.day, self.logs, 100, 101)

    def test_quality_does_not_treat_empty_complete_day_as_missing_or_forecast_ready(self):
        write_day(self.root, self.day, [], 100, 101)
        result = Dataset(self.root).get_daily_metrics(self.day)
        quality = result["data_quality"]
        self.assertEqual(result["metrics"]["swap_count"], 0)
        self.assertEqual(quality["coverage"]["status"], "complete")
        self.assertEqual(quality["issues"], [])
        self.assertEqual(quality["forecast_use"]["status"], "not_assessed")
        self.assertFalse(quality["provenance"]["independent_chain_verification"])
        self.assertIsNone(quality["provenance"]["finality"])

    def test_quality_identifies_missing_day_without_returning_partial_totals(self):
        from onchain_agent import server
        write_day(self.root, "2026-10-13", [], 110, 119)
        dataset = Dataset(self.root)
        quality = dataset.get_data_quality("2026-10-11", "2026-10-14")["data_quality"]
        self.assertEqual(quality["coverage"]["missing_dates_utc"], ["2026-10-12"])
        self.assertEqual(quality["coverage"]["locally_validated_dates_utc"], ["2026-10-11", "2026-10-13"])
        self.assertEqual(quality["coverage"]["status"], "partial")
        self.assertEqual(quality["forecast_use"]["status"], "blocked")
        with patch.object(server, "dataset", return_value=dataset):
            result = server.invoke("get_period_metrics", {"start": "2026-10-11", "end": "2026-10-14"})
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["facts"], [])
        self.assertNotIn("metrics", result)
        self.assertIn("missing_raw", [i["code"] for i in result["data_quality"]["issues"]])

    def test_quality_distinguishes_incomplete_collection_and_missing_status(self):
        write_day(self.root, self.day, self.logs, 100, 101, complete=False)
        quality = Dataset(self.root).get_data_quality(self.day, "2026-10-12")["data_quality"]
        self.assertEqual(quality["issues"][0]["code"], "incomplete_collection")
        self.assertEqual(quality["coverage"]["invalid_dates_utc"], [self.day])
        (self.root / "raw" / f"fetch_status_{self.day}.json").unlink()
        quality = Dataset(self.root).get_data_quality(self.day, "2026-10-12")["data_quality"]
        self.assertEqual(quality["issues"][0]["code"], "missing_fetch_status")
        self.assertEqual(quality["forecast_use"]["status"], "blocked")

    def test_quality_rejects_cross_day_block_gap_even_if_each_day_valid(self):
        write_day(self.root, "2026-10-12", [], 103, 110)
        quality = Dataset(self.root).get_data_quality(self.day, "2026-10-13")["data_quality"]
        self.assertEqual(len(quality["coverage"]["locally_validated_dates_utc"]), 2)
        self.assertEqual(quality["coverage"]["usable_periods_utc"], [])
        self.assertEqual(quality["integrity"]["status"], "failed")
        self.assertEqual(quality["issues"][0]["code"], "block_range_gap_or_overlap")
        self.assertEqual(quality["forecast_use"]["status"], "blocked")

    def test_failed_comparison_quality_keeps_both_requested_periods(self):
        from onchain_agent import server
        with patch.object(server, "dataset", return_value=Dataset(self.root)):
            result = server.invoke("compare_periods", {"a_start": "2026-10-10", "a_end": self.day,
                                                       "b_start": self.day, "b_end": "2026-10-12"})
        quality = result["data_quality"]
        self.assertEqual(len(quality["coverage"]["requested_periods_utc"]), 2)
        self.assertEqual(quality["coverage"]["missing_dates_utc"], ["2026-10-10"])
        self.assertEqual(result["facts"], [])

    def test_quality_inspection_rejects_unbounded_or_invalid_requests(self):
        dataset = Dataset(self.root)
        with self.assertRaisesRegex(DataError, "366"):
            dataset.get_data_quality("2025-01-01", "2027-01-01")
        quality = dataset.failure_quality("get_daily_metrics", {"day": "nonsense"}, ValueError("invalid date"))
        self.assertEqual(quality["coverage"]["status"], "unknown")
        self.assertEqual(quality["forecast_use"]["status"], "blocked")

    def test_raw_only_exact_signed_amounts_and_distinct_transactions(self):
        dataset = Dataset(self.root)
        result = dataset.get_daily_metrics(self.day)
        self.assertEqual(result["metrics"]["usdc_volume"], "200000.001235")
        self.assertEqual(result["metrics"]["swap_count"], 3)
        self.assertEqual(result["metrics"]["unique_swap_transactions"], 2)
        self.assertEqual(result["metrics"]["large_trade_count"], 2)
        self.assertEqual([result["metrics"][k] for k in ("event_count", "mint_count", "burn_count", "other_event_count")], [6, 1, 1, 1])
        self.assertEqual(dataset.get_large_trades(self.day)["trades"][0]["usdc"], "100000.001234")
        self.assertEqual(len(result["source_refs"][0]["fetch_status_sha256"]), 64)
        self.assertEqual(result["source_refs"][0]["file"], str((self.root / "raw" / f"events_{self.day}.ndjson").resolve()))
        self.assertEqual(result["source_refs"][0]["fetch_status_file"], str((self.root / "raw" / f"fetch_status_{self.day}.json").resolve()))
        # Even malformed processed files have no effect on a fresh query/audit.
        (self.root / "processed").mkdir()
        (self.root / "processed" / f"metrics_{self.day}.json").write_text("not json")
        self.assertEqual(Dataset(self.root).get_daily_metrics(self.day), result)
        self.assertTrue(audit(self.root)["all_checks_passed"])

    def test_inventory_updates_and_bad_other_day_is_isolated(self):
        dataset = Dataset(self.root)
        self.assertEqual(dataset.get_data_coverage()["available_dates"], [self.day])
        write_day(self.root, "2026-10-12", [], 102, 103, complete=False)
        self.assertEqual(dataset.get_data_coverage()["last_date"], "2026-10-12")
        self.assertEqual(dataset.get_daily_metrics(self.day)["status"], "ok")
        with self.assertRaisesRegex(DataError, "2026-10-12.*incomplete"):
            dataset.get_period_metrics(self.day, "2026-10-13")
        self.assertEqual(dataset.get_daily_metrics(self.day)["status"], "ok")

    def test_period_facts_weighted_ratios_and_empty_complete_day(self):
        write_day(self.root, "2026-10-12", [], 102, 103)
        dataset = Dataset(self.root)
        result = dataset.get_period_metrics(self.day, "2026-10-13")
        self.assertEqual(len(result["daily_metrics"]), 2)
        self.assertEqual(result["daily_metrics"][1]["usdc_volume"], "0")
        self.assertIsNone(result["daily_metrics"][1]["mean_swap_usdc"])
        self.assertEqual(result["metrics"]["large_trade_frequency"], "0.6666666666666666666666666667")
        ids = [f["id"] for f in result["facts"]]
        self.assertEqual(len(ids), len(set(ids)))
        report = {"claims": [{"fact_id": f["id"], **{k: f[k] for k in ("value", "unit", "evidence_ids")}}
                             for f in result["facts"]]}
        self.assertTrue(validate_report(report, [{"tool": "get_period_metrics", "result": result}])["passed"])
        one = dataset.get_period_metrics(self.day, "2026-10-12")
        self.assertEqual(len(one["facts"]), len({f["id"] for f in one["facts"]}))

    def test_missing_day_and_block_gap_are_not_partial_totals(self):
        write_day(self.root, "2026-10-13", [], 104, 105)
        with self.assertRaisesRegex(DataError, "missing dates: 2026-10-12"):
            Dataset(self.root).get_period_metrics(self.day, "2026-10-14")
        write_day(self.root, "2026-10-12", [], 103, 103)
        with self.assertRaisesRegex(DataError, "block-range gap"):
            Dataset(self.root).get_period_metrics(self.day, "2026-10-13")

    def test_missing_status_is_unavailable_not_assumed_complete(self):
        (self.root / "raw" / f"fetch_status_{self.day}.json").unlink()
        dataset = Dataset(self.root)
        self.assertEqual(dataset.get_data_coverage()["missing_fetch_status_dates"], [self.day])
        with self.assertRaisesRegex(DataError, "fetch_status"):
            dataset.get_daily_metrics(self.day)

    def test_invalid_raw_and_metadata_are_rejected(self):
        mutations = [lambda rows: rows.append(rows[-1].copy()),
                     lambda rows: rows[0].update(removed=True),
                     lambda rows: rows[0].update(address="0xwrong"),
                     lambda rows: rows[0].update(data="0x00"),
                     lambda rows: rows[0].update(blockTimestamp="0x0")]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                rows = json.loads(json.dumps(self.logs))
                mutate(rows)
                write_day(self.root, self.day, rows, 100, 101)
                with self.assertRaises(DataError):
                    Dataset(self.root).get_daily_metrics(self.day)
        for overrides in ({"logs": 100}, {"bytes": 0}, {"last_completed_block": 100}):
            with self.subTest(overrides=overrides):
                write_day(self.root, self.day, self.logs, 100, 101, **overrides)
                with self.assertRaises(DataError):
                    Dataset(self.root).get_daily_metrics(self.day)

    def test_hash_changes_are_rejected_for_raw_and_status(self):
        for name in (f"events_{self.day}.ndjson", f"fetch_status_{self.day}.json"):
            with self.subTest(name=name):
                write_day(self.root, self.day, self.logs, 100, 101)
                dataset = Dataset(self.root)
                dataset.get_daily_metrics(self.day)
                path = self.root / "raw" / name
                path.write_bytes(path.read_bytes() + b"\n")
                with self.assertRaisesRegex(DataError, "changed after validation"):
                    dataset.get_daily_metrics(self.day)

    def test_cross_day_transaction_duplicates_rejected(self):
        write_day(self.root, "2026-10-12", [log("2026-10-12", 1, 102, 0, tx=100)], 102, 103)
        with self.assertRaisesRegex(DataError, "across UTC"):
            Dataset(self.root).get_period_metrics(self.day, "2026-10-13")

    def test_mcp_records_missing_files_as_unavailable(self):
        from onchain_agent import server
        (self.root / "raw" / f"fetch_status_{self.day}.json").unlink()
        target = self.root / "tools.jsonl"
        with patch.object(server, "dataset", return_value=Dataset(self.root)), patch.dict(os.environ, {"RESEARCH_TOOL_LOG": str(target)}):
            result = server.invoke("get_daily_metrics", {"day": self.day})
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["facts"], [])
        self.assertEqual(json.loads(target.read_text())["result"], result)


if __name__ == "__main__":
    unittest.main()
