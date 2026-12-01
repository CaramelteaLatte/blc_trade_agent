"""Paired input corruption diagnostics. Recovery sources are explicit simulations."""
import bisect
import json
import random
from collections import defaultdict
from pathlib import Path
from .common import ROOT,OUTPUT,plan,save,digest,now
from .calibration import metrics
from ..forecasting import load_bundle
from ..forecast_models import predict,interval
from ..online_forecasting import rows_from_logs
from ..stream_data import validate_logs
from ..research import epoch,utc


def mutate(logs,scenario,t,seed):
    """No labels are accepted here; local gates never see removed identities."""
    out=list(logs);rng=random.Random(seed);declared_complete=True
    if scenario.startswith('random_'):
        fraction=int(scenario.split('_')[1].removesuffix('pct'))/100
        removed=set(rng.sample(range(len(out)),max(1,int(len(out)*fraction))))
        out=[r for i,r in enumerate(out) if i not in removed]
    elif scenario.startswith('known_gap_'):
        minutes=int(scenario.split('_')[2].removesuffix('m'))
        # A failed block chunk ending ten minutes before the decision.
        end=t-600;start=end-minutes*60
        out=[r for r in out if not start<=int(r['blockTimestamp'],16)<end];declared_complete=False
    elif scenario=='duplicate' and out:out.insert(len(out)//2,out[len(out)//2])
    elif scenario=='stale_20m':out=[r for r in out if int(r['blockTimestamp'],16)<t-1200]
    elif scenario in {'rpc_timeout','repair_unavailable'}:
        out=[r for r in out if not t-1800<=int(r['blockTimestamp'],16)<t-1500];declared_complete=False
    return out,declared_complete


def gate(logs,complete):
    if not complete:return 'declared_incomplete_collection'
    if not logs:return 'no_logs'
    try:validate_logs(logs,min(int(r['blockNumber'],16) for r in logs),max(int(r['blockNumber'],16) for r in logs))
    except (ValueError,KeyError,TypeError) as exc:return 'invalid_log:'+str(exc)
    return None


def forecast(logs,t,bundle,model):
    # Include one extra hour for initial prices; latest 24h define features.
    rows,_=rows_from_logs(logs,bundle['plan'],t-25*3600,t)
    row=next(r for r in rows if r['decision_time']==t)
    if row['input_issue']:return None,row['input_issue']
    p=float(predict(model,[row])[0]);lo,hi=interval(model,[p])
    return dict(point=p,lower=float(lo[0]),upper=float(hi[0])),None


def policy_result(policy,scenario,clean,variant,complete,t,bundle,model,cached):
    structural=None if policy=='no_structural_gate' else gate(variant,complete)
    pred,feature_issue=cached
    reason=structural or feature_issue;detected=bool(reason);repair_attempts=0;repaired=False
    if policy=='independent_check_and_repair_simulated' and variant!=clean:
        reason=reason or 'simulated_independent_response_disagrees';detected=True
    if reason and policy in {'gate_and_repair','independent_check_and_repair_simulated'}:
        repair_attempts=1
        if scenario!='repair_unavailable':
            # This is a clean-reference replay, not a network repair measurement.
            pred,reason=forecast(clean,t,bundle,model);reason=gate(clean,True) or reason;repaired=reason is None
    if reason:pred=None
    return pred,dict(reason=reason,detected=detected,repair_attempts=repair_attempts,repaired=repaired,
                     independent_comparison_units=int(policy=='independent_check_and_repair_simulated'))


def freeze():
    path=ROOT/'research/experiments_123_v1/corruption_seal.json'
    hashes={str(Path(__file__).relative_to(ROOT)):digest(__file__), 'research/experiments_123_v1/plan.json':digest(ROOT/'research/experiments_123_v1/plan.json')}
    if path.exists():
        if json.loads(path.read_text())['hashes']!=hashes:raise ValueError('Corruption source changed')
    else:save(path,dict(frozen_at_utc=now(),hashes=hashes))


def run():
    freeze();cfg=plan()['experiment_2'];bundle,_=load_bundle();md=bundle['targets']['volatility'];model=md['models'][md['selected_id']]
    logs=[];sources=[]
    # Input sources and targets remain immutable and separate from all variants.
    for path in sorted((ROOT/'data/raw').glob('events_*.ndjson')):
        if '2026-10-30'<=path.stem[7:]<='2026-11-20':
            logs.extend(json.loads(l) for l in path.read_bytes().splitlines());sources.append(dict(path=str(path.relative_to(ROOT)),sha256=digest(path)))
    logs.sort(key=lambda r:(int(r['blockNumber'],16),int(r['transactionIndex'],16),int(r['logIndex'],16)))
    times=[int(r['blockTimestamp'],16) for r in logs]
    clean_rows,_=rows_from_logs(logs,bundle['plan'],epoch('2026-10-30T00:00:00Z'),epoch(cfg['end']))
    clean_map={r['decision_time']:r for r in clean_rows};results=[];controls=[]
    for index,t in enumerate(range(epoch(cfg['start']),epoch(cfg['end']),cfg['spacing_hours']*3600)):
        clean=logs[bisect.bisect_left(times,t-25*3600):bisect.bisect_left(times,t)]
        target=clean_map[t]['targets']['volatility'];label_hash=digest_json(dict(t=t,target=target))
        clean_prediction,clean_issue=forecast(clean,t,bundle,model)
        # Verified-empty control: an absent block strictly between observed logs,
        # no events deleted. The empty response is simulated against clean input.
        blocks=sorted({int(r['blockNumber'],16) for r in clean})
        empty_block=next((a+1 for a,b in zip(blocks,blocks[1:]) if b>a+1),None)
        controls.append(dict(decision_utc=utc(t),clean_issue=clean_issue,empty_block=empty_block))
        for scenario_index,scenario in enumerate(cfg['scenarios']):
            variant,complete=mutate(clean,scenario,t,cfg['seed']+index*100+scenario_index)
            try:cached=forecast(variant,t,bundle,model)
            except (ValueError,KeyError,TypeError) as exc:cached=(None,'invalid_features:'+str(exc))
            corrupted=scenario not in {'clean','verified_empty_batch'}
            for policy in cfg['policies']:
                prediction,detail=policy_result(policy,scenario,clean,variant,complete,t,bundle,model,cached)
                usable=prediction is not None and target is not None and clean_issue is None
                record=dict(decision_utc=utc(t),scenario=scenario,policy=policy,clean_eligible=clean_issue is None and target is not None,
                     accepted=prediction is not None,scored=usable,corrupted=corrupted,actual=target,label_hash=label_hash,
                     removed_events=max(0,len(clean)-len(variant)),input_events=len(variant),**detail)
                if prediction:record.update(prediction)
                record['undetected_corruption']=bool(corrupted and prediction is not None and not detail['detected'])
                record['point_deviation_from_clean_bps']=abs(prediction['point']-clean_prediction['point']) if prediction and clean_prediction else None
                results.append(record)
        print(f'{index+1}/{cfg["nominal_windows"]} corruption windows finished',flush=True)
    summaries={}
    for policy in cfg['policies']:
        summaries[policy]={}
        for scenario in cfg['scenarios']:
            selected=[r for r in results if r['policy']==policy and r['scenario']==scenario and r['clean_eligible']]
            scored=[r for r in selected if r['scored']];summary=metrics(scored)
            summary.update(windows=len(selected),accepted=sum(r['accepted'] for r in selected),rejected=sum(not r['accepted'] for r in selected),detected=sum(r['detected'] for r in selected),undetected_corruption=sum(r['undetected_corruption'] for r in selected),repaired=sum(r['repaired'] for r in selected),repair_units=sum(r['repair_attempts'] for r in selected),independent_check_units=sum(r['independent_comparison_units'] for r in selected),mean_point_deviation_bps=sum(r['point_deviation_from_clean_bps'] for r in scored)/len(scored) if scored else None)
            summaries[policy][scenario]=summary
    out=OUTPUT/'corruption';save(out/'records.json',results);save(out/'summary.json',dict(created_at_utc=now(),policies=summaries,controls=controls,sources=sources,assumptions='Old-data diagnostic; synthetic corruptions; repair and independent-source responses are simulations using clean reference. Units count recovery episodes/comparisons, not real RPC requests or money. Rejection is not prediction accuracy.'))


def digest_json(value):
    import hashlib
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()

if __name__=='__main__':run()
