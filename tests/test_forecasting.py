import copy
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from onchain_agent.data_tools import DataError
from onchain_agent.forecast_features import COMMON, INTERACTIONS, build_rows, feature_at, partition
from onchain_agent.forecast_models import (backtest, fit_model, fit_target, interval, predict,
                                          residual_radius, signal, threshold_bps)
from onchain_agent.forecasting import forecast_at, load_plan, load_bundle, source_hashes
from onchain_agent.research import utc


def synthetic_rows(n=120):
    rng = np.random.default_rng(7)
    rows = []
    for index in range(n):
        features = {key: float(rng.normal()) for key in COMMON + list(INTERACTIONS.values())}
        features["rv_1h"] = abs(features["rv_1h"]) + 1
        rows.append({"features": features, "targets": {"volatility": 3 + 2 * features["rv_1h"],
                                                        "return": 2 * features["return_1h"] - .5}})
    return rows


class FeatureTests(unittest.TestCase):
    def setUp(self):
        self.plan = load_plan()
        self.hours = [{"start": i * 3600, "end": (i + 1) * 3600, "current_rv_bps": 10.0,
                       "return_bps": 1.0, "swap_count": 30, "usdc_volume": "100000",
                       "large_volume_share": .1, "signed_imbalance": .2, "liquidity_log_change": .01,
                       "open_price": 100.0, "close_price": 100.01} for i in range(27)]
        self.grid = [{"timestamp": t, "price": 100 + t / 1e6, "age_seconds": 1} for t in range(0, 27*3600 + 1, 300)]

    def test_future_outcomes_never_change_features(self):
        before = build_rows(self.hours, self.grid, self.plan)[23]
        changed = copy.deepcopy(self.hours)
        for row in changed[24:]:
            row.update(current_rv_bps=9999, return_bps=-9999, usdc_volume="9999999")
        after = build_rows(changed, self.grid, self.plan)[23]
        self.assertEqual(before["features"], after["features"])
        self.assertNotEqual(before["targets"], after["targets"])

    def test_missing_hour_and_stale_prices_block_inputs(self):
        hours = self.hours[:12] + self.hours[13:]
        self.assertEqual(feature_at(hours, 23, self.plan)[1], "missing_hour")
        self.hours[10]["current_rv_bps"] = None
        self.assertEqual(feature_at(self.hours, 23, self.plan)[1], "missing_or_stale_price_grid")

    def test_target_crossing_a_partition_is_purged(self):
        rows = build_rows(self.hours, self.grid, self.plan)
        selected, excluded = partition(rows, utc(24*3600), utc(24*3600 + 1800))
        self.assertEqual(selected, [])
        self.assertEqual(excluded["label_crosses_partition"], 1)

    def test_execution_proxy_must_follow_decision(self):
        decision = 24 * 3600
        for row in self.grid:
            if row["timestamp"] == decision + 300:
                row["age_seconds"] = 301
        self.assertIsNone(build_rows(self.hours, self.grid, self.plan)[23]["delayed_return_bps"])


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.plan = load_plan()
        self.plan["boosting"].update(n_estimators=5, min_samples_leaf=5)
        self.rows = synthetic_rows()

    def test_json_round_trip_preserves_linear_and_tree_predictions(self):
        for kind in ("ridge_10", "boosting"):
            model = fit_model(self.rows[:80], "volatility", "combined", kind, self.plan)
            decoded = json.loads(json.dumps(model))
            np.testing.assert_allclose(predict(model, self.rows[80:]), predict(decoded, self.rows[80:]), atol=1e-10)
            self.assertNotIn("pickle", json.dumps(decoded))

    def test_calibration_labels_change_intervals_not_selected_fit(self):
        train, val, cal = self.rows[:70], self.rows[70:95], self.rows[95:]
        first = fit_target(train, val, cal, "return", self.plan)
        changed = copy.deepcopy(cal)
        for row in changed:
            row["targets"]["return"] += 1000
        second = fit_target(train, val, changed, "return", self.plan)
        self.assertEqual(first["selected_id"], second["selected_id"])
        self.assertEqual(first["validation_scores"], second["validation_scores"])
        key = first["selected_id"]
        np.testing.assert_allclose(predict(first["models"][key], val), predict(second["models"][key], val))
        self.assertGreater(second["models"][key]["calibration_radius_bps"], first["models"][key]["calibration_radius_bps"])

    def test_corrected_residual_order_statistic_and_nonnegative_volatility(self):
        self.assertEqual(residual_radius(range(9), [0]*9, .2), 7)
        with self.assertRaises(ValueError):
            residual_radius([1], [0], .1)
        lower, upper = interval({"target": "volatility", "calibration_radius_bps": 5}, [2])
        self.assertEqual((lower[0], upper[0]), (0, 7))

    def test_frozen_artifact_tampering_is_rejected(self):
        from onchain_agent.data_tools import sha256
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "bundle.json").write_text('{"version":"test"}')
            (root / "manifest.json").write_text(json.dumps({"artifact_sha256": {"bundle.json": sha256(root / "bundle.json")}, "source_sha256": source_hashes()}))
            self.assertEqual(load_bundle(root)[0]["version"], "test")
            (root / "bundle.json").write_text('{"version":"tampered"}')
            with self.assertRaisesRegex(DataError, "changed"):
                load_bundle(root)

    def test_costs_and_uncertainty_prevent_unsupported_buy_signal(self):
        self.assertEqual(signal(-100, 200, self.plan), "observe")
        threshold = threshold_bps(self.plan)
        self.assertEqual(signal(threshold, threshold + 1, self.plan), "observe")
        self.assertEqual(signal(threshold + 1, threshold + 2, self.plan), "buy")
        self.assertEqual(signal(-threshold - 2, -threshold - 1, self.plan), "sell")

    def test_flat_start_backtest_never_profits_from_sell_as_short(self):
        rows = [{"decision_utc": "2026-11-01T00:00:00Z", "label_end_utc": "2026-11-01T01:00:00Z",
                 "delayed_return_bps": -100, "entry_price": 100.0, "exit_price": 99.0}]
        result = backtest(rows, [{"return_lower_bps": -200, "return_upper_bps": -100}], self.plan)
        self.assertEqual(result["trades"], 0)
        self.assertEqual(result["net_return_pct"], 0)
        result = backtest(rows, [{"return_lower_bps": 100, "return_upper_bps": 200}], self.plan)
        expected = (math.exp(-100/10000) * (1 - 12/10000)**2 - 1) * 100
        self.assertAlmostEqual(result["net_return_pct"], expected)


class ReplaySafetyTests(unittest.TestCase):
    def test_calibration_in_the_future_rejects_replay_before_reading_data(self):
        bundle = {"plan": load_plan()}
        with patch("onchain_agent.forecasting.load_bundle", return_value=(bundle, {})), \
                patch("onchain_agent.forecasting.dataset_rows") as read:
            with self.assertRaisesRegex(DataError, "leak future"):
                forecast_at("2026-10-31T23:00:00Z")
            read.assert_not_called()

    def test_missing_input_returns_unavailable_without_prediction_or_facts(self):
        bundle = {"plan": load_plan()}
        with tempfile.TemporaryDirectory() as folder, \
                patch("onchain_agent.forecasting.load_bundle", return_value=(bundle, {})), \
                patch("onchain_agent.forecasting.predict_rows") as inference:
            (Path(folder) / "raw").mkdir()
            result = forecast_at("2026-11-12T12:00:00Z", data_dir=Path(folder))
            self.assertEqual(result["status"], "unavailable")
            self.assertEqual(result["research_signal"], "unavailable")
            self.assertFalse(result["forecast_complete"])
            self.assertEqual(result["facts"], [])
            self.assertNotIn("prediction", result)
            inference.assert_not_called()
