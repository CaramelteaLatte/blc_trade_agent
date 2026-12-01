import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from onchain_agent.data_tools import Dataset
from onchain_agent.self_review import refine, query_key


def report(queries=()):
    return json.dumps({"answer_markdown": "Evidence-based draft", "claims": [
        {"fact_id": "known", "value": "1", "unit": "events", "evidence_ids": ["source"]}],
        "limitations": ["Not causal"], "follow_up_queries": list(queries)})


def proposal(day):
    return {"reason": "Need the comparison day's data", "tool": "get_daily_metrics", "arguments": {"day": day}}


class SelfReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.result = {"status": "ok", "facts": [{"id": "known", "value": "1", "unit": "events", "evidence_ids": ["source"]}],
                       "source_refs": [{"id": "source", "file": "test", "sha256": "test"}]}
        (self.root / "tool_results.jsonl").write_text(json.dumps({"tool": "get_daily_metrics", "arguments": {"day": "2026-10-01"}, "result": self.result}) + "\n")
        self.dataset = Mock(spec=Dataset)
        self.dataset.get_daily_metrics.return_value = self.result

    def test_new_query_is_executed_logged_and_followed_by_revised_answer(self):
        callback = Mock(return_value=report())
        result = refine(report([proposal("2026-10-02")]), "compare days", self.root, callback, dataset=self.dataset)
        self.assertEqual(json.loads(result)["follow_up_queries"], [])
        self.dataset.get_daily_metrics.assert_called_once_with(day="2026-10-02")
        callback.assert_called_once()
        rows = (self.root / "tool_results.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(rows[-1])["origin"], "self_review")
        self.assertTrue((self.root / "draft_0.json").exists())
        self.assertEqual(json.loads((self.root / "self_review.json").read_text())["stop_reason"], "no_proposed_gaps")

    def test_duplicate_and_nonlocal_query_do_not_execute(self):
        callback = Mock()
        bad = {"reason": "Try a different service", "tool": "get_live_metrics", "arguments": {}}
        refine(report([proposal("2026-10-01"), bad]), "question", self.root, callback, dataset=self.dataset)
        callback.assert_not_called()
        self.dataset.get_daily_metrics.assert_not_called()
        self.assertEqual(query_key("get_large_trades", {"day": "x"}), query_key("get_large_trades", {"day": "x", "limit": 5}))

    def test_two_round_budget_prevents_unbounded_followups(self):
        callback = Mock(side_effect=[report([proposal("2026-10-03")]), report([proposal("2026-10-04")])])
        result = json.loads(refine(report([proposal("2026-10-02")]), "question", self.root, callback, dataset=self.dataset))
        self.assertEqual(callback.call_count, 2)
        self.assertEqual(self.dataset.get_daily_metrics.call_count, 2)
        self.assertIn("round_budget_exhausted", result["limitations"][-1])

    def test_invalid_numbers_stop_before_any_extra_query(self):
        broken = json.loads(report([proposal("2026-10-02")]))
        broken["claims"][0]["value"] = "999"
        with self.assertRaisesRegex(ValueError, "numerical validation"):
            refine(json.dumps(broken), "question", self.root, Mock(), dataset=self.dataset)
        self.dataset.get_daily_metrics.assert_not_called()

    def test_disabled_mode_preserves_answer_without_extra_calls(self):
        callback = Mock()
        response = report([proposal("2026-10-02")])
        self.assertEqual(refine(response, "question", self.root, callback, enabled=False), response)
        callback.assert_not_called()
