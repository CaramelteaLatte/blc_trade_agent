"""Audit saved evidence after all runs; does not change scores or models."""
import json
from pathlib import Path
from .common import ROOT,OUTPUT,digest,save,plan,now
from .agent_run import verify
from .calibration import freeze as verify_calibration
from .corruption import freeze as verify_corruption
from .agent_score import parse_report
from ..benchmark.runner import verify_seal,lines
from ..forecasting import load_bundle
from ..data_tools import Dataset
from ..research import epoch


def audit():
    load_bundle();verify_seal();seal=verify();verify_calibration();verify_corruption();issues=[];cfg=plan()
    for start,end in [('2026-10-30','2026-11-21'),('2026-11-19','2026-11-21')]:
        quality=Dataset().get_data_quality(start,end)['data_quality']
        if quality['coverage']['status']!='complete' or quality['integrity']['status']!='passed':issues.append('historical_source_quality:'+start)
    trials=[]
    for spec in seal['order']:
        d=OUTPUT/'agent/trials'/spec['id'];path=d/'result.json'
        if not path.exists():issues.append('missing_trial:'+spec['id']);continue
        result=json.loads(path.read_text());requests=lines(d/'requests.jsonl');tools=lines(d/'tools.jsonl')
        if len(tools)>cfg['experiment_1']['max_tools']:issues.append('tool_attempt_budget:'+spec['id'])
        if sum(t['phase']=='draft' for t in tools)>5:issues.append('draft_tool_attempt_budget:'+spec['id'])
        calls=[r for r in requests if r['type']=='request']
        if len(calls)>10:issues.append('llm_budget:'+spec['id'])
        if any(r['tools']!=['mcp__research_eval__query'] or r['reasoning']!='low' or r['maxTokens']!=3000 for r in calls):issues.append('request_configuration:'+spec['id'])
        if not result.get('failure') and (len(result.get('turns',[]))!=2 or any(parse_report(t['response']) is None for t in result['turns'])):issues.append('two_stage_response:'+spec['id'])
        trials.append(dict(id=spec['id'],failure=result.get('failure'),tool_attempts=len(tools),llm_requests=len(calls)))
    records=json.loads((OUTPUT/'corruption/records.json').read_text())
    if len(records)!=48*12*4:issues.append('corruption_record_count')
    labels={}
    for r in records:
        key=r['decision_utc'];value=(r['actual'],r['label_hash'])
        if key in labels and labels[key]!=value:issues.append('corrupted_label:'+key)
        labels[key]=value
    summary=json.loads((OUTPUT/'corruption/summary.json').read_text())
    for source in summary['sources']:
        if digest(ROOT/source['path'])!=source['sha256']:issues.append('historical_source_changed:'+source['path'])
    cp=OUTPUT/'calibration/predictions.json';calibration_records=[]
    if not cp.exists():issues.append('missing_calibration_results')
    else:
        calibration_records=json.loads(cp.read_text());points={}
        for r in calibration_records:
            t=epoch(r['decision_utc']);last=r['latest_label_available_at']
            if last is not None and last>t:issues.append('future_label:'+r['decision_utc'])
            if r['scored']!=(r['decision_utc'][:10] not in cfg['experiment_3']['excluded_test_dates']):issues.append('wrong_test_filter')
            if r['decision_utc'] in points and points[r['decision_utc']]!=r['point']:issues.append('point_model_difference')
            points[r['decision_utc']]=r['point']
        for r in json.loads((OUTPUT/'calibration/summary.json').read_text())['sources']:
            if 'events_path' in r:
                for k in ['events','manifest']:
                    if digest(r[k+'_path'])!=r[k+'_sha256']:issues.append('new_source_changed:'+r['date'])
                manifest=json.loads(Path(r['manifest_path']).read_text())
                ranges=manifest['completed_block_ranges'];first,last=manifest['requested_blocks']
                if not manifest['collection_complete'] or manifest['finality']!='finalized':issues.append('incomplete_manifest:'+r['date'])
                if not ranges or ranges[0][0]!=first or ranges[-1][1]!=last or any(b[0]!=a[1]+1 for a,b in zip(ranges,ranges[1:])):issues.append('manifest_block_gap:'+r['date'])
                if manifest['snapshot_sha256']!=r['events_sha256'] or manifest['bytes']!=Path(r['events_path']).stat().st_size:issues.append('manifest_snapshot_mismatch:'+r['date'])
                period=manifest['period_utc'];start=epoch(r['date']+'T00:00:00Z')
                if epoch(period['start_inclusive'])!=start or epoch(period['end_exclusive'])!=start+86400:issues.append('manifest_date_window:'+r['date'])
            elif digest(ROOT/r['path'])!=r['sha256']:issues.append('warmup_source_changed')
    report=dict(checked_at_utc=now(),passed=not issues,issues=issues,agent_trials=len(trials),failed_agent_trials=sum(bool(r['failure']) for r in trials),corruption_records=len(records),distinct_clean_labels=len(labels),calibration_records=len(calibration_records),checks=['Original model and v1 benchmark unchanged','Registered v2 case/reference/code/input hashes unchanged','Tool catalog and two-stage limits','Clean fault-study labels unchanged across variants','Raw source hashes unchanged','Matured-label timestamps and identical point predictions','Previously exposed dates excluded from interval scoring'])
    save(OUTPUT/'integrity.json',report);save(ROOT/'docs/experiments_123/results/integrity.json',report)
    print(json.dumps(report,ensure_ascii=False))
    if issues:raise SystemExit(1)

if __name__=='__main__':audit()
