import unittest
from decimal import Decimal
from unittest.mock import patch

from onchain_agent.data_tools import Dataset
from onchain_agent.trade_structure import get_trade_structure, volume_decomposition
from onchain_agent.transaction_charts import aggregate_swaps


class TradeStructureTests(unittest.TestCase):
    def test_large_concentration_uses_all_swaps_and_compares_ordinary_activity(self):
        day = "2026-10-01"
        from datetime import datetime, timezone
        start = int(datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp())
        swaps = [{"timestamp": start + i * 60, "amount0_raw": 100000 * 10**6, "amount1_raw": -1} for i in range(8)]
        swaps += [{"timestamp": start, "amount0_raw": 1000 * 10**6, "amount1_raw": -1},
                  {"timestamp": start + 3600, "amount0_raw": -3000 * 10**6, "amount1_raw": 1}]
        derived = aggregate_swaps(swaps, [day])
        data = {**derived, "period_utc": {"start_inclusive": day, "end_exclusive": "2026-10-02"},
                "data_quality": {}, "pool": "pool", "totals": {"swap_count": 10, "usdc_volume": "804000"},
                "source_refs": [{"id": "snapshot:" + day, "date_utc": day}], "definitions": {}, "limitations": []}
        with patch("onchain_agent.trade_structure.analyze", return_value=data):
            result = get_trade_structure(day, "2026-10-02", 1)
        self.assertEqual(result["top_large_hours"][0]["large_swap_count"], 8)
        self.assertEqual(result["concentration"]["top_hours_large_volume_percentage"], "100")
        self.assertEqual(result["concentration"]["same_hours_ordinary_volume_percentage"], "25")
        self.assertTrue(any(f["value"] == "8" and f["metric"] == "large_swap_count" for f in result["facts"]))

    def test_symmetric_contributions_reconcile_and_reverse_sign(self):
        for a, b in [({"swap_count": 2, "usdc_volume": "20"}, {"swap_count": 4, "usdc_volume": "80"}),
                     ({"swap_count": 7, "usdc_volume": "11.123456"}, {"swap_count": 3, "usdc_volume": "6.765432"})]:
            result, reverse = volume_decomposition(a, b), volume_decomposition(b, a)
            total = sum(Decimal(result[k]) for k in ("count_contribution_usdc", "mean_size_contribution_usdc", "rounding_residual_usdc"))
            self.assertLess(abs(total - Decimal(result["volume_change_usdc"])), Decimal("1e-24"))
            for key in result:
                self.assertLess(abs(Decimal(result[key]) + Decimal(reverse[key])), Decimal("1e-24"))
        self.assertEqual(Decimal(volume_decomposition({"swap_count": 2, "usdc_volume": "20"}, {"swap_count": 4, "usdc_volume": "80"})["count_contribution_usdc"]), Decimal(30))

    def test_empty_period_does_not_invent_a_mean_trade_size(self):
        result = volume_decomposition({"swap_count": 0, "usdc_volume": "0"}, {"swap_count": 1, "usdc_volume": "100"})
        self.assertEqual(result["volume_change_usdc"], "100")
        self.assertIsNone(result["count_contribution_usdc"])

    def test_existing_raw_tools_share_identical_evidence_and_validate_together(self):
        from onchain_agent.validation import validate_report
        dataset = Dataset()
        daily = dataset.get_daily_metrics("2026-10-08")
        structure = dataset.get_trade_structure("2026-10-08", "2026-10-09")
        self.assertEqual(daily["source_refs"], structure["source_refs"])
        self.assertEqual(structure["concentration"]["large_swap_count"], 103)
        self.assertEqual(structure["totals"]["usdc_volume"], "77325273.742395")
        claims = [{"fact_id": f["id"], "value": f["value"], "unit": f["unit"], "evidence_ids": f["evidence_ids"]}
                  for f in daily["facts"] + structure["facts"]]
        validation = validate_report({"claims": claims}, [{"tool": "get_daily_metrics", "result": daily},
                                                           {"tool": "get_trade_structure", "result": structure}])
        self.assertTrue(validation["passed"], validation["errors"])
