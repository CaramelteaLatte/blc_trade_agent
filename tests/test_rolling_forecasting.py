import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from onchain_agent import server
from onchain_agent.data_tools import sha256
from onchain_agent.forecasting import load_plan, predict_rows, source_hashes
from onchain_agent.research import epoch
from onchain_agent.rolling_forecasting import issue_rolling, rolling_status, score_rolling
from onchain_agent.stream_data import atomic_json
from onchain_agent.validation import validate_report
from test_online_forecasting import SimulatedCollector, valid_log


class RollingCollector(SimulatedCollector):
    def collect_window(self, start, end, finality="latest"):
        logs, manifest, folder = super().collect_window(start, end, finality)
        manifest.update(period_utc={"start_inclusive": self.time_text(start), "end_exclusive": self.time_text(end)},
                        logs=len(logs), requested_blocks=[int(logs[0]["blockNumber"], 16), int(logs[-1]["blockNumber"], 16)])
        atomic_json(folder / "manifest.json", manifest)
        return logs, manifest, folder

    @staticmethod
    def time_text(stamp):
        from onchain_agent.research import utc
        return utc(stamp)


class RollingForecastTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.model = self.root / "model"
        self.model.mkdir()
        targets = {}
        for target, kind in (("volatility", "persistence"), ("return", "zero")):
            name = "baseline/" + kind
            targets[target] = {"selected_id": name, "models": {name: {
                "target": target, "kind": kind, "group": "baseline", "constant": 0.0,
                "calibration_radius_bps": 20.0}}}
        bundle = {"version": "test-model", "plan": load_plan(), "frozen_at_utc": "2026-11-01T00:00:00Z", "targets": targets}
        atomic_json(self.model / "bundle.json", bundle)
        atomic_json(self.model / "manifest.json", {"source_sha256": source_hashes(),
                                                   "artifact_sha256": {"bundle.json": sha256(self.model / "bundle.json")}})
        self.as_of = epoch("2026-11-12T12:52:48Z")
        self.now = self.as_of + 20
        self.collector = RollingCollector(self.root / "snapshots", self.as_of)
        self.collector.rpc.head = 7800
        self.records = self.root / "records"

    def issue(self):
        return issue_rolling(folder=self.model, root=self.records, collector=self.collector, clock=lambda: self.now)

    def test_non_hourly_request_publishes_numeric_prediction_with_actual_coverage(self):
        result = self.issue()
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(result["forecast_mode"], "rolling")
        self.assertEqual(epoch(result["as_of_utc"]), self.as_of)
        self.assertEqual(epoch(result["target_period_utc"]["end_exclusive"]), self.as_of + 3600)
        self.assertEqual(epoch(result["input_period_utc"]["start_inclusive"]), self.as_of - 86400)
        self.assertEqual(epoch(result["collection_period_utc"]["start_inclusive"]), self.as_of - 25*3600)
        self.assertEqual(result["publication_delay_seconds"], 20)
        self.assertTrue(result["input_quality"]["collection_complete"])
        self.assertEqual(result["input_quality"]["finality"], "latest")
        self.assertEqual(result["research_signal"], "observe")
        self.assertFalse(result["validation_scope"]["rolling_holdout_evaluated"])
        self.assertNotIn("return_actual_bps", result["prediction"])
        self.assertGreater(result["market_context"]["recent_swap_count"], 0)
        claims = [{"fact_id": f["id"], "value": f["value"], "unit": f["unit"], "evidence_ids": f["evidence_ids"]}
                  for f in result["facts"]]
        self.assertTrue(validate_report({"claims": claims}, [{"tool": "get_live_eth_forecast", "result": result}])["passed"])

    def test_cold_collection_refreshes_cutoff_before_inference(self):
        collect = self.collector.collect_window
        def slow_once(start, end, finality="latest"):
            result = collect(start, end, finality)
            if len(self.collector.calls) == 1:
                self.now += 420
                self.collector.rpc.head += 35
            return result
        with patch.object(self.collector, "collect_window", side_effect=slow_once), patch(
                "onchain_agent.rolling_forecasting.predict_rows", wraps=predict_rows) as predict:
            result = self.issue()
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(epoch(result["as_of_utc"]), self.as_of + 420)
        self.assertEqual(result["input_quality"]["collection_passes"], 2)
        self.assertEqual(result["publication_delay_seconds"], 20)
        predict.assert_called_once()
        self.assertEqual(predict.call_args.args[1][0]["targets"], {"return": None, "volatility": None})

    def test_persistently_slow_collection_is_bounded_and_has_no_prediction(self):
        collect = self.collector.collect_window
        def slow(start, end, finality="latest"):
            result = collect(start, end, finality)
            self.now += 420
            self.collector.rpc.head += 35
            return result
        with patch.object(self.collector, "collect_window", side_effect=slow), patch(
                "onchain_agent.rolling_forecasting.predict_rows") as predict:
            result = self.issue()
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("stale", result["reason"])
        self.assertEqual(len(self.collector.calls), 3)
        self.assertTrue(result["input_quality"]["collection_complete"])
        self.assertEqual(result["facts"], [])
        predict.assert_not_called()
        self.assertFalse((self.records / "issued").exists())

    def test_stale_head_does_not_start_collection(self):
        self.now += 121
        result = self.issue()
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("stale", result["reason"])
        self.assertEqual(self.collector.calls, [])

    def test_incomplete_collection_is_not_converted_to_observe(self):
        collect = self.collector.collect_window
        def incomplete(start, end, finality="latest"):
            logs, manifest, folder = collect(start, end, finality)
            manifest["collection_complete"] = False
            atomic_json(folder / "manifest.json", manifest)
            return logs, manifest, folder
        with patch.object(self.collector, "collect_window", side_effect=incomplete):
            result = self.issue()
        self.assertEqual(result["research_signal"], "unavailable")
        self.assertFalse(result["forecast_complete"])
        self.assertFalse(result["input_quality"]["collection_complete"])
        self.assertEqual(result["facts"], [])

    def test_target_event_is_rejected_instead_of_leaking_into_features(self):
        collect = self.collector.collect_window
        def future_event(start, end, finality="latest"):
            logs, manifest, folder = collect(start, end, finality)
            logs.append(valid_log(self.collector.rpc.head, self.collector.rpc.base))
            return logs, manifest, folder
        with patch.object(self.collector, "collect_window", side_effect=future_event):
            result = self.issue()
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("outside", result["reason"])
        self.assertFalse((self.records / "issued").exists())

    def test_reuse_preserves_original_publication_time_and_rejects_reorg(self):
        first = self.issue()
        count = len(self.collector.calls)
        self.now += 12
        again = self.issue()
        self.assertTrue(again["existing_record"])
        self.assertEqual(first["issued_at_utc"], again["issued_at_utc"])
        self.assertEqual(len(self.collector.calls), count)
        self.collector.rpc.reorg = True
        self.assertEqual(self.issue()["status"], "unavailable")

    def test_due_scoring_uses_the_same_shifted_hour_without_changing_record(self):
        self.assertEqual(self.issue()["status"], "ok")
        path = next((self.records / "issued").glob("*.json"))
        before = path.read_bytes()
        pending = score_rolling(root=self.records, collector=self.collector, clock=lambda: self.as_of + 3500)
        self.assertEqual(pending["results"][0]["status"], "pending")
        self.collector.rpc.head += 600
        scored = score_rolling(root=self.records, collector=self.collector, clock=lambda: self.as_of + 7200)
        self.assertEqual(scored["results"][0]["status"], "scored", scored)
        self.assertEqual(self.collector.calls[-1][:2], (self.as_of - 3600, self.as_of + 3600))
        self.assertEqual(path.read_bytes(), before)
        status = rolling_status(root=self.records)
        self.assertEqual(status["summary"]["live_rpc"]["issued"], 0)
        self.assertEqual(status["summary"]["simulated_rpc"]["scored"], 1)
        self.assertEqual(status["forecast_mode"], "rolling")

    def test_server_defaults_to_rolling_and_retains_explicit_hourly_mode(self):
        result = {"status": "ok", "facts": [], "source_refs": []}
        with patch("onchain_agent.rolling_forecasting.issue_rolling", return_value=dict(result)) as rolling, patch(
                "onchain_agent.online_forecasting.issue_live", return_value=dict(result)) as hourly, patch.dict(
                    "os.environ", {"RESEARCH_TOOL_LOG": ""}):
            server.get_live_eth_forecast()
            rolling.assert_called_once()
            hourly.assert_not_called()
            server.get_live_eth_forecast(mode="hourly")
            hourly.assert_called_once()
            self.assertEqual(server.get_live_eth_forecast(mode="invented")["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
