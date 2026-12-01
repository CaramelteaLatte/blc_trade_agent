import copy
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from onchain_agent.benchmark.build import SUITE
from onchain_agent.benchmark.reference import reference
from onchain_agent.benchmark.scoring import grade, equal
from onchain_agent.benchmark.server import invoke
from onchain_agent.benchmark.tools import analyze


def fixture():
    rows=[]
    for i,(group,amount,tx) in enumerate([("A",100000000000,"tx1"),("A",-1000000,"tx1"),("B",-2000000,"tx2")]):
        rows.append(dict(id=str(i),group=group,timestamp_utc="2000-01-01T00:00:00Z",transaction_hash=tx,
                         block_number=1,log_index=i,amount0_raw=str(amount),amount1_raw="-1" if amount>0 else "1"))
    return dict(id="packet:test",groups={g:{"collection_complete":True} for g in "AB"},rows=rows)


class BenchmarkTests(unittest.TestCase):
    def test_exact_threshold_signed_flow_and_event_not_transaction_count(self):
        m=analyze(fixture(),"totals",["A","B"])["metrics"]
        for key,value in dict(volume_usdc="100003",swap_count="3",unique_transactions="2",large_count="1",
                              buy_usdc="100000",sell_usdc="3",net_buy_usdc="99997").items():
            self.assertEqual(Decimal(m[key]),Decimal(value))
        self.assertAlmostEqual(float(m["large_frequency"]),1/3,places=7)
        self.assertIsNone(m["unique_users"])

    def test_additive_attribution_can_have_negative_contributions(self):
        m=analyze(fixture(),"attribution",["A","B"])["metrics"]
        self.assertEqual(Decimal(m["volume_change_usdc"]),Decimal("-99999"))
        self.assertEqual(Decimal(m["count_contribution_usdc"])+Decimal(m["mean_contribution_usdc"]),Decimal("-99999"))

    def test_fail_closed_does_not_emit_partial_totals(self):
        for failure in ("missing_group","incomplete_collection","duplicate_log"):
            packet=fixture()
            if failure=="missing_group": del packet["groups"]["B"]
            elif failure=="incomplete_collection": packet["groups"]["B"]["collection_complete"]=False
            else: packet["rows"].append(copy.deepcopy(packet["rows"][0]))
            result=analyze(packet,"totals",["A","B"])
            self.assertEqual(result["reason_code"],failure)
            self.assertEqual(result["metrics"],{})

    def test_separate_sql_oracle_agrees_on_frozen_samples(self):
        for case in json.loads((SUITE/"cases.json").read_text()):
            packet=json.loads((SUITE/"packets"/f'{case["id"]}.json').read_text())
            expected=reference(packet,case)
            result=analyze(packet,case["operation"],case["groups"],row_id=case.get("row_id",""))
            if expected["status"]=="unavailable":
                self.assertIn(result["reason_code"],expected["required_codes"])
            else:
                for field,value in expected["answers"].items():
                    self.assertTrue(equal(result["metrics"].get(field),value,field),(case["id"],field))

    def test_failures_and_abstention_cannot_pass_the_scorer(self):
        oracle=dict(status="unavailable",answers={"volume_usdc":None},required_codes=["missing_group"])
        report=dict(status="answered",answers={"volume_usdc":None},conclusion_codes=["missing_group"],evidence_ids=["packet:test"])
        self.assertEqual(grade(report,oracle,fixture())["correct"],0)
        report["status"]="unavailable"
        self.assertTrue(grade(report,oracle,fixture())["task_pass"])
        self.assertFalse(grade(report,oracle,fixture(),failure="timeout")["task_pass"])
        self.assertFalse(equal(True,"1","swap_count"))
        self.assertFalse(equal("NaN","1","mean_usdc"))

    def test_model_and_review_share_one_calculation_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            log=Path(tmp)/"calls.jsonl"
            args=dict(operation="totals",groups=["A"])
            self.assertEqual(invoke(fixture(),log,args,budget=1)["status"],"ok")
            self.assertEqual(invoke(fixture(),log,args,origin="self_review",budget=1)["reason_code"],"tool_budget_exceeded")
            self.assertEqual(len(log.read_text().splitlines()),2)


if __name__=="__main__": unittest.main()
