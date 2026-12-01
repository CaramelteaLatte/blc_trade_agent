import json
import tempfile
import unittest
from pathlib import Path
from onchain_agent.experiments.common import ROOT,plan
from onchain_agent.experiments.calibration import Calibrator,metrics
from onchain_agent.experiments.corruption import mutate,gate,forecast
from onchain_agent.experiments.agent_score import equal,parse_report,grade
from onchain_agent.experiments.agent_cases import CASES
from onchain_agent.experiments.agent_tools import query_case,invoke

class CalibrationTests(unittest.TestCase):
    def test_delayed_outcomes_do_not_change_issue(self):
        cfg=plan()['experiment_3'];warm=[dict(available_at=i,point=10,actual=10+i) for i in range(30)]
        c=Calibrator(cfg,warm);first=c.issue(100,50,20)
        self.assertEqual(first['rolling_residual_168h']['radius'],27)
        c.observe_later(3600,1000,50,first)
        before=c.issue(4499,50,20);self.assertAlmostEqual(before['adaptive_residual_168h']['alpha'],.1)
        self.assertEqual(before['rolling_residual_168h']['radius'],27)
        after=c.issue(4500,50,20)
        self.assertLess(after['adaptive_residual_168h']['alpha'],before['adaptive_residual_168h']['alpha'])
        self.assertEqual(after['adaptive_residual_168h']['latest_label_available_at'],4500)
        self.assertEqual(after['frozen_original']['lower'],30)
        self.assertEqual(after['frozen_original']['upper'],70)
    def test_future_warmup_not_used_and_bounds(self):
        cfg=plan()['experiment_3'];c=Calibrator(cfg,[dict(available_at=1000,point=0,actual=999)])
        self.assertIsNone(c.issue(999,10,2)['rolling_residual_168h']['lower']);self.assertEqual(len(c.residuals),0)
        for i in range(500):
            c.pending.append(dict(available_at=1000+i,actual=999,point=0,adaptive_lower=0,adaptive_upper=1))
        c.mature(2000);self.assertEqual(c.alpha,.01);self.assertEqual(len(c.residuals),168)
    def test_interval_score_and_zero_floor(self):
        m=metrics([dict(actual=20,point=10,lower=0,upper=15)])
        self.assertEqual(m['interval_score'],115);self.assertEqual(m['coverage'],0)

class AgentEvidenceTests(unittest.TestCase):
    def test_parser_and_utc_equivalence(self):
        self.assertTrue(equal('2026-10-16T16:00:00+00:00','2026-10-16T16:00:00Z','utc_start'))
        self.assertFalse(equal('2026-10-16T16:00:00','2026-10-16T16:00:00Z','utc_start'))
        self.assertIsNotNone(parse_report('Public progress. {"status":"answered","answers":{}}'))
        self.assertIsNone(parse_report('{"status":"answered","answers":{}} trailing garbage'))
    def test_independent_sql_matches_raw_tools(self):
        cases={c['id']:c for c in json.loads((CASES/'cases.json').read_text())};ref=json.loads((CASES/'reference.json').read_text())
        for case_id,end in [('R1','2026-10-13'),('R2','2026-10-17'),('R5','2026-10-15'),('R6','2026-10-10'),('F5','2026-10-10'),('F6','2026-10-21')]:
            c=cases[case_id];m=query_case(c['data_root'],'period',dict(start=c['dates'][0],end=end))['metrics']
            for a,b in [('volume_usdc','usdc_volume'),('observed_volume_usdc','usdc_volume'),('swap_count','swap_count'),('mean_usdc','mean_swap_usdc'),('large_count','large_trade_count'),('large_frequency','large_trade_frequency'),('transactions','unique_swap_transactions')]:
                if a in ref[case_id]['answers']:self.assertTrue(equal(m[b],ref[case_id]['answers'][a],a),(case_id,a,m[b]))
        for case_id in ['F1','F2','F3']:
            c=cases[case_id];end={'F1':'2026-10-15','F2':'2026-10-16','F3':'2026-10-17'}[case_id]
            self.assertEqual(query_case(c['data_root'],'period',dict(start=c['dates'][0],end=end))['status'],'unavailable')
    def test_no_evidence_credit_for_nonexistent_ids(self):
        ref=dict(status='answered',answers={'x':1});r=dict(status='answered',answers={'x':1},evidence_ids=['query:999'])
        self.assertFalse(grade(r,ref,[])['task_pass']);self.assertEqual(grade(r,ref,[])['correct'],1)

class CorruptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logs=[json.loads(l) for l in (ROOT/'data/raw/events_2026-11-01.ndjson').read_bytes().splitlines()]
        cls.t=max(int(r['blockTimestamp'],16) for r in cls.logs)+1
    def test_silent_deletion_not_given_to_gate(self):
        modified,complete=mutate(self.logs,'random_5pct',self.t,1)
        self.assertTrue(complete);self.assertLess(len(modified),len(self.logs));self.assertIsNone(gate(modified,complete))
    def test_duplicate_and_declared_gap(self):
        for name in ['duplicate','known_gap_5m','rpc_timeout']:
            modified,complete=mutate(self.logs,name,self.t,1);self.assertIsNotNone(gate(modified,complete))
    def test_mutation_never_modifies_original_and_empty_control(self):
        before=json.dumps(self.logs,sort_keys=True)
        for name in plan()['experiment_2']['scenarios']:mutate(self.logs,name,self.t,42)
        self.assertEqual(before,json.dumps(self.logs,sort_keys=True))
        modified,complete=mutate(self.logs,'verified_empty_batch',self.t,42);self.assertEqual(modified,self.logs);self.assertTrue(complete)

    def test_input_only_prediction_matches_frozen_evaluation_and_stale_rejects(self):
        import csv
        from onchain_agent.forecasting import load_bundle
        from onchain_agent.research import epoch
        bundle,_=load_bundle();data=bundle['targets']['volatility'];model=data['models'][data['selected_id']]
        t=epoch('2026-11-01T01:00:00+00:00')
        prior=[json.loads(l) for l in (ROOT/'data/raw/events_2026-10-31.ndjson').read_bytes().splitlines()]
        logs=[r for r in prior+self.logs if t-25*3600<=int(r['blockTimestamp'],16)<t]
        result,issue=forecast(logs,t,bundle,model);self.assertIsNone(issue)
        with (ROOT/'reports/forecasting/eth-hourly-v1/evaluation/predictions.csv').open() as f:
            expected=next(r for r in csv.DictReader(f) if r['decision_utc']=='2026-11-01T01:00:00+00:00')
        self.assertAlmostEqual(result['point'],float(expected['volatility_prediction_bps']),places=10)
        stale,_=mutate(logs,'stale_20m',t,1);result,issue=forecast(stale,t,bundle,model)
        self.assertIsNone(result);self.assertEqual(issue,'missing_or_stale_price_grid')

if __name__=='__main__':unittest.main()
