"""Unavailable forecasts must remain reportable without invented predictions."""

import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from onchain_agent import server
from onchain_agent.rpc import RpcSettings
from onchain_agent.stream_rpc import PersistentRpcClient, normalize_proxy_bypass
from onchain_agent.validation import validate_report


class ForecastFailureTests(unittest.TestCase):
    def setUp(self):
        self.report = {"answer_markdown": "当前预测不可用，不能用旧记录替代。",
                       "claims": [], "limitations": ["No current forecast was issued."]}
        self.fact = {"id": "online-status/live_rpc/issued", "value": "1", "unit": "records",
                     "evidence_ids": ["online-status:example"]}
        self.status = {"tool": "get_online_forecast_status", "result": {
            "status": "ok", "data_mode": "online_evaluation", "study_complete": True,
            "facts": [self.fact], "source_refs": [{"id": "online-status:example", "sha256": "example"}]}}
        self.failed = {"tool": "get_live_eth_forecast", "result": {
            "status": "unavailable", "data_mode": "prospective_forecast", "forecast_complete": False,
            "research_signal": "unavailable", "facts": [], "source_refs": []}}

    def test_failed_or_waiting_forecast_does_not_require_saved_status_counts(self):
        for status in ("unavailable", "waiting_for_boundary"):
            with self.subTest(status=status):
                self.failed["result"]["status"] = status
                result = validate_report(self.report, [self.failed, self.status])
                self.assertTrue(result["passed"], result)
                self.assertEqual(result["checked_claim_count"], 0)

    def test_status_query_alone_still_requires_claims(self):
        self.assertFalse(validate_report(self.report, [self.status])["passed"])

    def test_successful_forecast_or_metrics_still_require_claims(self):
        for tool in ("get_live_eth_forecast", "get_daily_metrics"):
            observed = copy.deepcopy(self.status)
            observed["tool"] = tool
            observed["result"].update(data_mode="prospective_forecast" if tool == "get_live_eth_forecast" else "local_raw",
                                      forecast_complete=True)
            with self.subTest(tool=tool):
                self.assertFalse(validate_report(self.report, [self.failed, self.status, observed])["passed"])

    def test_incomplete_success_is_not_exempted(self):
        self.status["result"]["study_complete"] = False
        self.assertFalse(validate_report(self.report, [self.failed, self.status])["passed"])

    def test_optional_status_claims_are_still_verified(self):
        claim = {"fact_id": self.fact["id"], "value": self.fact["value"],
                 "unit": self.fact["unit"], "evidence_ids": self.fact["evidence_ids"]}
        self.report["claims"] = [claim]
        self.assertTrue(validate_report(self.report, [self.failed, self.status])["passed"])
        claim["value"] = "999"
        self.assertFalse(validate_report(self.report, [self.failed, self.status])["passed"])
        claim["fact_id"] = "invented-current-forecast"
        self.assertFalse(validate_report(self.report, [self.failed, self.status])["passed"])

    def test_unexpected_tool_failure_is_recorded_and_redacted(self):
        rpc_url = "https://eth-mainnet.g.alchemy.com/v2/test-private-key"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tools.jsonl"
            progress = Path(folder) / "progress.jsonl"
            with patch.dict(os.environ, {"ALCHEMY_RPC_URL": rpc_url, "RESEARCH_TOOL_LOG": str(path),
                                         "RESEARCH_PROGRESS_LOG": str(progress)}), patch(
                    "onchain_agent.rolling_forecasting.issue_rolling", side_effect=RuntimeError("Failure at " + rpc_url)):
                result = server.get_live_eth_forecast()
            self.assertEqual(result["status"], "unavailable")
            self.assertEqual(result["error_type"], "RuntimeError")
            self.assertFalse(result["forecast_complete"])
            self.assertEqual(result["facts"], [])
            self.assertEqual(json.loads(path.read_text())["result"], result)
            for content in (json.dumps(result), path.read_text(), progress.read_text()):
                self.assertNotIn("test-private-key", content)
            self.assertIn("实时预测状态", progress.read_text())


class ProxyCompatibilityTests(unittest.TestCase):
    def test_harness_loopback_bypass_allows_http_client_initialization(self):
        bypass = "localhost,127.0.0.1,::1,[::1]"
        with patch.dict(os.environ, {"NO_PROXY": bypass, "no_proxy": bypass}), patch(
                "httpx.Client.send", side_effect=AssertionError("No request expected")):
            client = PersistentRpcClient(RpcSettings("https://eth-mainnet.g.alchemy.com/v2/offline-test"))
            self.addCleanup(client.close)
            self.assertEqual(client.request_count, 0)
            self.assertEqual(os.environ["no_proxy"], "localhost,127.0.0.1,::1,::1")

    def test_bypass_normalization_preserves_other_rules_and_proxy_routes(self):
        bypass = "example.com,.local,*,[::1]:8080,http://[::1]:8080,[not-ipv6],[2001:db8::1]"
        for name in ("NO_PROXY", "no_proxy"):
            with self.subTest(name=name), patch.dict(os.environ, {
                    name: bypass, "HTTPS_PROXY": "http://127.0.0.1:7890"}, clear=True):
                normalize_proxy_bypass()
                self.assertEqual(os.environ[name], bypass.replace("[2001:db8::1]", "2001:db8::1"))
                self.assertEqual(os.environ["HTTPS_PROXY"], "http://127.0.0.1:7890")
                self.assertEqual(len(os.environ), 2)
                expected = os.environ[name]
                normalize_proxy_bypass()
                self.assertEqual(os.environ[name], expected)


if __name__ == "__main__":
    unittest.main()
