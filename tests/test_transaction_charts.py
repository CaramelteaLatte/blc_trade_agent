import unittest
from datetime import datetime, timezone
from decimal import Decimal

from onchain_agent.data_tools import DataError
from onchain_agent.transaction_charts import aggregate_swaps


def swap(day, amount0, amount1, hour=0):
    stamp = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) + hour * 3600
    return {"timestamp": stamp, "amount0_raw": amount0, "amount1_raw": amount1}


class TransactionChartTests(unittest.TestCase):
    def test_exact_volume_direction_and_threshold_boundary(self):
        day = "2026-10-01"
        data = [swap(day, 100000000000, -1), swap(day, -100000000001, 1),
                swap(day, 99999999999, -1), swap(day, 5, 0), swap(day, 0, 1)]
        result = aggregate_swaps(data, [day])
        row = result["daily"][0]
        self.assertEqual(row["swap_count"], 5)
        self.assertEqual(row["usdc_volume"], "300000.000005")
        self.assertEqual(result["concentration"]["large_swap_count"], 2)
        self.assertEqual(result["concentration"]["large_usdc_volume"], "200000.000001")
        self.assertEqual(row["buy_weth_usdc_volume"], "199999.999999")
        self.assertEqual(row["sell_weth_usdc_volume"], "100000.000001")
        self.assertEqual(row["unclassified_usdc_volume"], "0.000005")
        self.assertEqual(row["unclassified_swap_count"], 2)
        self.assertEqual(row["swap_net_usdc_to_pool"], "100000.000003")
        self.assertEqual(sum(Decimal(row[k]) for k in ("buy_weth_usdc_volume", "sell_weth_usdc_volume", "unclassified_usdc_volume")), Decimal(row["usdc_volume"]))

    def test_fixed_bins_cover_every_swap_without_double_counting(self):
        day = "2026-10-01"
        amounts = [0, 1, 100*10**6-1, 100*10**6, 1000*10**6, 10000*10**6, 100000*10**6]
        result = aggregate_swaps([swap(day, a, -1) for a in amounts], [day])
        bins = result["size_distribution"]
        self.assertEqual([r["swap_count"] for r in bins], [3, 1, 1, 1, 1])
        self.assertEqual(sum(Decimal(r["usdc_volume"]) for r in bins), Decimal(sum(amounts)) / 10**6)
        self.assertAlmostEqual(sum(float(r["volume_percentage"]) for r in bins), 100)

    def test_utc_hour_boundaries_zero_hours_and_missing_dates(self):
        dates = ["2026-10-01", "2026-10-02"]
        result = aggregate_swaps([swap(dates[0], 1, -1, 23), swap(dates[1], 2, -1, 0)], dates)
        self.assertEqual(len(result["hourly"]), 48)
        self.assertEqual(result["hourly"][23]["usdc_volume"], "0.000001")
        self.assertEqual(result["hourly"][24]["usdc_volume"], "0.000002")
        self.assertEqual(result["hourly"][0]["swap_count"], 0)
        with self.assertRaises(DataError):
            aggregate_swaps([swap("2026-10-03", 1, -1)], dates)

    def test_empty_day_has_no_artificial_direction_or_ratio(self):
        result = aggregate_swaps([], ["2026-10-01"])
        self.assertIsNone(result["daily"][0]["directional_imbalance_percentage"])
        self.assertIsNone(result["concentration"]["large_volume_percentage"])
        self.assertEqual(result["daily"][0]["usdc_volume"], "0")


if __name__ == "__main__":
    unittest.main()
