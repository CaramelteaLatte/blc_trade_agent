import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from onchain_agent.data_tools import ROOT, DataError, sha256
from onchain_agent.forecasting import load_plan, source_hashes
from onchain_agent.online_forecasting import issue_live, score_due, online_status, workflow_lock, rows_from_logs, watch
from onchain_agent.forecast_features import dataset_rows
from onchain_agent.research import epoch
from onchain_agent.rpc import RpcError, block_header
from onchain_agent.rpc import RpcSettings
from onchain_agent.stream_rpc import PersistentRpcClient
from onchain_agent.stream_data import WindowCollector, atomic_json, validate_logs
from onchain_agent.validation import validate_report
from test_live_data import FakeRpc, hash_value
from test_research_study import abi_log


def valid_log(block, base, *, include_time=True):
    log = abi_log()
    log.update(blockNumber=hex(block), blockHash=hash_value(block + 1), transactionHash=hash_value(block + 100000),
               blockTimestamp=hex(base + block * 12), logIndex="0x0")
    if not include_time:
        log.pop("blockTimestamp")
    return log


class StreamCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_empty_success_is_cached_and_missing_timestamp_gets_header(self):
        rpc = FakeRpc()
        rpc.logs = [valid_log(85, rpc.base, include_time=False)]
        first = WindowCollector(rpc, self.root)
        logs, manifest, _ = first.collect_window(rpc.base + 80*12, rpc.base + 100*12)
        self.assertTrue(manifest["collection_complete"])
        self.assertEqual(logs[0]["blockTimestamp"], hex(rpc.base + 85*12))
        rpc.log_ranges.clear()
        _, second, _ = WindowCollector(rpc, self.root).collect_window(rpc.base + 80*12, rpc.base + 100*12)
        self.assertEqual(second["cache_hits"], 2)
        self.assertEqual(rpc.log_ranges, [])  # includes the successful empty chunk

    def test_interrupted_range_resumes_without_refetching_completed_chunk(self):
        rpc = FakeRpc()
        original = rpc.call
        def fail(method, params):
            if method == "eth_getLogs" and int(params[0]["fromBlock"], 16) >= 90:
                raise RpcError("simulated interruption")
            return original(method, params)
        rpc.call = fail
        with self.assertRaises(RpcError):
            WindowCollector(rpc, self.root).collect_window(rpc.base + 80*12, rpc.base + 100*12)
        manifests = list((self.root / "windows").glob("*/manifest.json"))
        self.assertFalse(json.loads(manifests[0].read_text())["collection_complete"])
        rpc.call = original
        rpc.log_ranges.clear()
        _, result, _ = WindowCollector(rpc, self.root).collect_window(rpc.base + 80*12, rpc.base + 100*12)
        self.assertEqual(result["cache_hits"], 1)
        self.assertEqual(rpc.log_ranges, [(90, 99)])

    def test_corrupt_cache_is_refetched_and_reorg_does_not_publish_snapshot(self):
        rpc = FakeRpc()
        start, end = rpc.base + 80*12, rpc.base + 100*12
        WindowCollector(rpc, self.root).collect_window(start, end)
        (self.root / "chunks/80-89.json").write_text('{"broken":true}')
        rpc.log_ranges.clear()
        _, result, _ = WindowCollector(rpc, self.root).collect_window(start, end)
        self.assertEqual(result["cache_repairs"], 1)
        self.assertIn((80, 89), rpc.log_ranges)
        rpc.reorg = True
        with self.assertRaisesRegex(RpcError, "reorganized"):
            WindowCollector(rpc, self.root).collect_window(start, end)

    def test_duplicate_and_conflicting_block_metadata_rejected(self):
        a = valid_log(2, 0)
        with self.assertRaises(DataError):
            validate_logs([a, a], 0, 10)
        b = {**a, "logIndex": "0x1", "blockTimestamp": "0x999"}
        with self.assertRaises(DataError):
            validate_logs([a, b], 0, 10)


class PooledTransportTests(unittest.TestCase):
    def test_rate_limit_retry_is_sanitized_and_records_shared_cooldown(self):
        import httpx
        calls = []
        def handler(request):
            body = json.loads(request.content)
            calls.append(body)
            if len(calls) == 1:
                return httpx.Response(429, text="secret-bearing provider message")
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": "0x1"})
        rpc = PersistentRpcClient(RpcSettings("https://eth-mainnet.g.alchemy.com/v2/test-secret"))
        rpc.client.close()
        rpc.client = httpx.Client(transport=httpx.MockTransport(handler))
        self.addCleanup(rpc.close)
        with patch.object(rpc, "pace"), patch("onchain_agent.rpc.time.sleep"):
            self.assertEqual(rpc.call("eth_chainId", []), "0x1")
        self.assertEqual(rpc.rate_limit_responses, 1)
        self.assertEqual(rpc.request_count, 2)
        self.assertGreater(rpc._next_request, 0)

    def test_redirect_is_not_followed_or_allowed_to_expose_credentials(self):
        import httpx
        rpc = PersistentRpcClient(RpcSettings("https://eth-mainnet.g.alchemy.com/v2/test-secret"))
        rpc.client.close()
        requests = []
        def handler(request):
            requests.append(request)
            return httpx.Response(302, headers={"Location": "https://elsewhere.invalid/"})
        rpc.client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
        self.addCleanup(rpc.close)
        with self.assertRaises(RpcError) as caught:
            rpc.call("eth_chainId", [])
        self.assertNotIn("test-secret", str(caught.exception))
        self.assertEqual(len(requests), 1)


class SimulatedCollector:
    simulated = True

    def __init__(self, root, as_of):
        self.root, self.as_of, self.calls = root, as_of, []
        self.rpc = FakeRpc(head=7805)
        self.rpc.base = as_of - 26*3600

    def collect_window(self, start, end, finality="latest"):
        self.calls.append((start, end, finality))
        folder = self.root / str(len(self.calls))
        folder.mkdir(parents=True)
        logs = [valid_log((stamp - self.rpc.base)//12, self.rpc.base) for stamp in range(start + 12, end, 120)]
        (folder / "events.ndjson").write_text("".join(json.dumps(log) + "\n" for log in logs))
        manifest = {"id": "simulation-" + str(len(self.calls)), "collection_complete": True, "finality": finality,
                    "anchor": block_header(self.rpc, finality), "rpc_requests": 1, "cache_hits": 0}
        atomic_json(folder / "manifest.json", manifest)
        return logs, manifest, folder


class OnlineLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.model = self.root / "model"
        self.model.mkdir()
        plan = load_plan()
        targets = {}
        for target, kind in [("volatility", "persistence"), ("return", "zero")]:
            identity = "baseline/" + kind
            targets[target] = {"selected_id": identity, "models": {identity: {"target": target, "kind": kind,
                                "group": "baseline", "constant": 0.0, "calibration_radius_bps": 20.0}}}
        bundle = {"version": "test-model", "plan": plan, "frozen_at_utc": "2026-11-01T00:00:00Z", "targets": targets}
        atomic_json(self.model / "bundle.json", bundle)
        atomic_json(self.model / "manifest.json", {"source_sha256": source_hashes(), "artifact_sha256": {"bundle.json": sha256(self.model / "bundle.json")}})
        self.as_of = epoch("2026-11-12T12:00:00Z")
        self.collector = SimulatedCollector(self.root / "snapshots", self.as_of)
        self.records = self.root / "records"

    def issue(self, delay=60):
        return issue_live(folder=self.model, root=self.records, collector=self.collector, clock=lambda: self.as_of + delay)

    def test_publish_before_outcome_pending_then_score_without_changing_prediction(self):
        result = self.issue()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["evidence_mode"], "simulated_rpc")
        path = next((self.records / "issued").glob("*.json"))
        original = path.read_bytes()
        before = len(self.collector.calls)
        pending = score_due(root=self.records, collector=self.collector, clock=lambda: self.as_of + 3599)
        self.assertEqual(pending["results"][0]["status"], "pending")
        self.assertEqual(len(self.collector.calls), before)
        self.collector.rpc.head += 600
        done = score_due(root=self.records, collector=self.collector, clock=lambda: self.as_of + 7200)
        self.assertEqual(done["results"][0]["status"], "scored")
        self.assertEqual(done["results"][0]["scores"]["return"]["actual_bps"], 0)
        self.assertEqual(path.read_bytes(), original)
        status = online_status(root=self.records)
        self.assertEqual(status["summary"]["live_rpc"]["scored"], 0)
        self.assertEqual(status["summary"]["simulated_rpc"]["scored"], 1)

    def test_repeat_issue_reuses_immutable_record_without_rpc(self):
        result = self.issue()
        before = len(self.collector.calls)
        repeated = self.issue(delay=120)
        self.assertTrue(repeated["existing_record"])
        self.assertEqual(result["issued_at_utc"], repeated["issued_at_utc"])
        self.assertEqual(len(self.collector.calls), before)

    def test_late_publication_warms_cache_without_claiming_a_forecast(self):
        self.collector.rpc.head += 20
        with patch("onchain_agent.online_forecasting.predict_rows") as predict:
            result = self.issue(delay=301)
        self.assertEqual(result["status"], "waiting_for_boundary")
        self.assertFalse(result["forecast_complete"])
        self.assertEqual(result["facts"], [])
        predict.assert_not_called()
        self.assertFalse((self.records / "issued").exists())

    def test_rpc_failure_has_no_forecast_and_is_saved_as_failed_attempt(self):
        with patch.object(self.collector, "collect_window", side_effect=RpcError("simulated 429")):
            result = self.issue()
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["facts"], [])
        self.assertEqual(len(list((self.records / "attempts").glob("*.json"))), 1)

    def test_input_reorg_invalidates_instead_of_scoring(self):
        self.issue()
        self.collector.rpc.reorg = True
        result = score_due(root=self.records, collector=self.collector, clock=lambda: self.as_of + 7200)
        self.assertEqual(result["results"][0]["status"], "invalidated_reorg")
        self.assertNotIn("scores", result["results"][0])

    def test_modified_issued_record_is_rejected(self):
        self.issue()
        path = next((self.records / "issued").glob("*.json"))
        path.write_text(path.read_text().replace('"observe"', '"buy"'))
        result = score_due(root=self.records, collector=self.collector, clock=lambda: self.as_of + 7200)
        self.assertEqual(result["results"][0]["status"], "unavailable")
        self.assertIn("changed", result["results"][0]["reason"])

    def test_lock_prevents_two_concurrent_publishers(self):
        with workflow_lock(self.records):
            with self.assertRaisesRegex(DataError, "Another"):
                self.issue()

    def test_incomplete_prospective_result_cannot_supply_verified_claims(self):
        result = self.issue()
        claims = [{"fact_id": f["id"], "value": f["value"], "unit": f["unit"], "evidence_ids": f["evidence_ids"]} for f in result["facts"]]
        self.assertTrue(validate_report({"claims": claims}, [{"tool": "get_live_eth_forecast", "result": result}])["passed"])
        result["forecast_complete"] = False
        self.assertFalse(validate_report({"claims": claims}, [{"tool": "get_live_eth_forecast", "result": result}])["passed"])

    def test_monitor_stops_after_real_score_and_saves_finished_state(self):
        status = {"summary": {"live_rpc": {"scored": 1}}}
        with patch("onchain_agent.online_forecasting.ONLINE_ROOT", self.records), \
                patch("onchain_agent.online_forecasting.issue_live", return_value={"status": "waiting_for_boundary"}), \
                patch("onchain_agent.online_forecasting.score_due", return_value={"results": []}), \
                patch("onchain_agent.online_forecasting.online_status", return_value=status), \
                patch("onchain_agent.online_forecasting.time.sleep") as sleep:
            self.assertEqual(watch(minutes=1, stop_after_scores=1, progress=lambda _: None), status)
            sleep.assert_not_called()
        self.assertEqual(json.loads((self.records / "monitor/run.json").read_text())["status"], "finished")


class OnlineOfflineParityTests(unittest.TestCase):
    def test_stream_window_and_daily_snapshot_have_identical_model_features(self):
        plan = load_plan()
        end = epoch("2026-10-05T12:00:00Z")
        start = end - 25*3600
        logs = []
        for day in ("2026-10-04", "2026-10-05"):
            for line in (ROOT / "data/raw" / f"events_{day}.ndjson").read_bytes().splitlines():
                log = json.loads(line)
                if start <= int(log["blockTimestamp"], 16) < end:
                    logs.append(log)
        online, _ = rows_from_logs(logs, plan, start, end)
        offline, _ = dataset_rows(plan, "2026-10-04T00:00:00Z", "2026-10-06T00:00:00Z", cutoff=end)
        self.assertIsNone(online[-1]["input_issue"])
        self.assertEqual(online[-1]["features"], offline[-1]["features"])
        self.assertEqual(online[-1]["targets"], {"volatility": None, "return": None})
