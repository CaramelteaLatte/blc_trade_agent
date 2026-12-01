import copy
import importlib.util
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from onchain_agent.data_tools import ROOT, sha256
from onchain_agent.research import epoch, load_plan
from onchain_agent.research_questions import (build_features, correlation, fit_question,
                                              intervals, load_questions, run_questions)
from onchain_agent.validation import validate_report
from scripts.audit_data import SWAP


def synthetic_rows():
    plan = load_plan()
    split = epoch(plan["split_utc"])
    return [{"phase": "train" if i < 40 else "test", "current_rv_bps": float(i % 7 + 1),
             "next_rv_bps": float(2*(i % 7 + 1) + 3*(i % 10 >= 9) + 5),
             "usdc_volume_numeric": float(i % 10), "large_swap_count": 3,
             "decision_time": split + (i-40)*3600} for i in range(136)]


class QuestionMathTests(unittest.TestCase):
    def test_exact_amounts_direction_and_zero_leg_handling(self):
        plan = load_plan()
        start = epoch(plan["start_utc"])
        plan["end_utc_exclusive"] = "2026-10-01T02:00:00+00:00"
        amounts = [(200000*10**6, -1), (-100000*10**6, 1), (50000*10**6, 0)]
        swaps = [{"timestamp": start + i, "price": 2000.0, "tx_hash": str(i), "log_index": i,
                  "block": 1, "amount0_raw": a, "amount1_raw": b} for i, (a, b) in enumerate(amounts)]
        hours, _, daily, _, _ = build_features(swaps, plan)
        row = hours[0]
        self.assertEqual(row["usdc_volume"], "350000")
        self.assertEqual(row["large_usdc_volume"], "300000")
        self.assertEqual(row["buy_weth_usdc_volume"], "200000")
        self.assertEqual(row["sell_weth_usdc_volume"], "100000")
        self.assertEqual(row["unclassified_usdc_volume"], "50000")
        self.assertEqual(row["swap_net_usdc_to_pool"], "150000")
        self.assertAlmostEqual(row["directional_imbalance"], 1/3)
        self.assertAlmostEqual(row["large_volume_share"], 6/7)
        self.assertEqual(daily[0]["swap_count"], 3)
        self.assertIsNone(hours[1]["directional_imbalance"])

    def test_test_values_do_not_change_threshold_or_fits(self):
        config = load_questions()
        rows, other = synthetic_rows(), synthetic_rows()
        for row in other[40:]:
            row.update(usdc_volume_numeric=10**9, current_rv_bps=10**8, next_rv_bps=10**7)
        first, _ = fit_question(rows, config["questions"][0], config)
        changed, _ = fit_question(other, config["questions"][0], config)
        for key in ("threshold", "threshold_training_hours", "base_fit", "augmented_fit"):
            self.assertEqual(first[key], changed[key])
        self.assertNotIn("signal", rows[0])

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "NumPy independently checks regression")
    def test_regression_matches_independent_numpy(self):
        import numpy as np
        config = load_questions()
        result, rows = fit_question(synthetic_rows(), config["questions"][0], config)
        train = [r for r in rows if r["phase"] == "train"]
        x = np.array([[1, r["current_rv_bps"], float(r["signal"])] for r in train])
        y = np.array([r["next_rv_bps"] for r in train])
        coefficients = np.linalg.lstsq(x, y, rcond=None)[0]
        fit = result["augmented_fit"]
        np.testing.assert_allclose(coefficients, [fit["intercept"], fit["current_rv_coefficient"], fit["signal_coefficient"]], atol=1e-10)
        self.assertAlmostEqual(result["threshold"], float(np.quantile([r["usdc_volume_numeric"] for r in train], .9)))

    def test_correlations_with_known_values_and_constant_series(self):
        self.assertAlmostEqual(correlation([1, 2, 3], [3, 2, 1]), -1)
        self.assertIsNone(correlation([1, 1], [2, 3]))
        self.assertIsNone(correlation([1], [2]))

    def test_block_intervals_are_reproducible_and_adjustment_widens_them(self):
        config, plan = load_questions(), load_plan()
        plan["bootstrap_repetitions"] = 100
        _, rows = fit_question(synthetic_rows(), config["questions"][0], config)
        rows = [r for i, r in enumerate(rows) if i != 49]  # Preserve a missing time slot.
        first = intervals(rows, plan, config)
        self.assertEqual(first, intervals(rows, plan, config))
        self.assertEqual(first["comparisons_in_family"], 6)
        self.assertLessEqual(first["effect_adjusted_interval_bps"][0], first["effect_ci95_bps"][0])
        self.assertGreaterEqual(first["effect_adjusted_interval_bps"][1], first["effect_ci95_bps"][1])
        for row in rows:
            row["signal"] = False
        self.assertEqual(intervals(rows, plan, config)["effect_adjusted_interval_bps"], [None, None])


class QuestionArtifactTests(unittest.TestCase):
    def test_raw_reference_totals_common_samples_and_artifacts(self):
        with tempfile.TemporaryDirectory() as folder:
            result, output = run_questions(output_root=folder)
            # Independently parse the raw ABI rather than using the feature builder.
            amounts, large, buy, sell = [], [], [], []
            study_plan = json.loads((ROOT / "research/study_plan.json").read_text())
            for path in (ROOT / "data/raw").glob("events_*.ndjson"):
                if not study_plan["start_utc"][:10] <= path.stem[7:] < study_plan["end_utc_exclusive"][:10]:
                    continue
                for line in path.read_bytes().splitlines():
                    log = json.loads(line)
                    if log["topics"][0] != SWAP:
                        continue
                    a, b = [int(log["data"][2+i*64:2+(i+1)*64], 16) for i in (0, 1)]
                    a = a - 2**256 if a >= 2**255 else a
                    b = b - 2**256 if b >= 2**255 else b
                    amounts.append(abs(a))
                    if abs(a) >= 100000*10**6:
                        large.append(abs(a))
                    if a > 0 and b < 0:
                        buy.append(a)
                    elif a < 0 and b > 0:
                        sell.append(-a)
            c, d = result["descriptive"]["concentration"], result["descriptive"]["direction"]
            self.assertEqual(c["swap_count"], len(amounts))
            self.assertEqual(Decimal(c["large_usdc_volume"]), Decimal(sum(large)) / 10**6)
            self.assertEqual(Decimal(d["buy_weth_usdc_volume"]), Decimal(sum(buy)) / 10**6)
            self.assertEqual(Decimal(d["sell_weth_usdc_volume"]), Decimal(sum(sell)) / 10**6)
            self.assertEqual((result["train_hours"], result["test_hours"]), (142, 96))
            baseline = result["questions"][0]["prediction_scores"]["base"]
            for question in result["questions"]:
                g = question["test_groups"]
                self.assertEqual(g["signal_hours"] + g["non_signal_hours"], 96)
                self.assertEqual(question["prediction_scores"]["base"], baseline)
            manifest = json.loads((output / "manifest.json").read_text())
            for name, digest in manifest["output_sha256"].items():
                self.assertEqual(sha256(output / name), digest)
            for ref in result["source_refs"]:
                self.assertEqual(sha256(Path(ref["file"])), ref["sha256"])
            report = {"answer_markdown": "Research", "limitations": result["limitations"], "claims": [
                {"fact_id": f["id"], "value": f["value"], "unit": f["unit"], "evidence_ids": f["evidence_ids"]}
                for f in result["facts"]]}
            observations = [{"tool": "get_research_questions", "result": result}]
            self.assertTrue(validate_report(report, observations)["passed"])
            result["study_complete"] = False
            self.assertFalse(validate_report(report, observations)["passed"])


if __name__ == "__main__":
    unittest.main()
