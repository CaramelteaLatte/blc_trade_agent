"""Delayed-label chronological calibration; point model stays frozen."""
import csv
import json
import math
from collections import deque
from pathlib import Path
import numpy as np
from .common import ROOT,OUTPUT,save,digest,now,plan
from ..research import epoch,utc
from ..forecast_models import predict,residual_radius
from ..forecasting import load_bundle
from ..online_forecasting import rows_from_logs
from ..stream_data import validate_logs

class Calibrator:
    def __init__(self,cfg,warmup):
        self.cfg=cfg;self.alpha=1-cfg['nominal_coverage'];self.pending=[]
        self.residuals=deque(maxlen=cfg['residual_window'])
        self.warmup=sorted(warmup,key=lambda r:r['available_at']);self.used_until=None
    def mature(self,t):
        ready=[r for r in self.warmup+self.pending if r['available_at']<=t]
        self.warmup=[r for r in self.warmup if r['available_at']>t]
        self.pending=[r for r in self.pending if r['available_at']>t]
        for r in sorted(ready,key=lambda r:r['available_at']):
            self.residuals.append(abs(r['actual']-r['point']));self.used_until=r['available_at']
            if 'adaptive_lower' in r:
                miss=int(not r['adaptive_lower']<=r['actual']<=r['adaptive_upper'])
                lo,hi=self.cfg['adaptive_alpha_bounds']
                self.alpha=min(hi,max(lo,self.alpha+self.cfg['adaptive_step']*((1-self.cfg['nominal_coverage'])-miss)))
    def radius(self,alpha):
        n=len(self.residuals);rank=math.ceil((n+1)*(1-alpha))
        if not 1<=rank<=n:return None
        return sorted(self.residuals)[rank-1]
    def issue(self,t,point,fixed_radius):
        self.mature(t)
        radii={'frozen_original':fixed_radius,'rolling_residual_168h':self.radius(1-self.cfg['nominal_coverage']),'adaptive_residual_168h':self.radius(self.alpha)}
        return {m:dict(point=point,lower=max(0,point-r) if r is not None else None,upper=point+r if r is not None else None,
                      radius=r,calibration_n=len(self.residuals),alpha=self.alpha if m.startswith('adaptive') else 1-self.cfg['nominal_coverage'],latest_label_available_at=self.used_until) for m,r in radii.items()}
    def observe_later(self,label_end,actual,point,issued):
        # The outcome is queued and cannot alter a prediction before its maturity.
        adaptive=issued['adaptive_residual_168h']
        item=dict(available_at=label_end+self.cfg['label_availability_delay_seconds'],actual=actual,point=point)
        if adaptive['lower'] is not None:item.update(adaptive_lower=adaptive['lower'],adaptive_upper=adaptive['upper'])
        self.pending.append(item)

def metrics(rows,alpha=.1):
    usable=[r for r in rows if r.get('lower') is not None and r.get('actual') is not None]
    if not usable:return dict(n=0)
    a=np.array([r['actual'] for r in usable]);lo=np.array([r['lower'] for r in usable]);hi=np.array([r['upper'] for r in usable]);p=np.array([r['point'] for r in usable])
    return dict(n=len(usable),coverage=float(np.mean((a>=lo)&(a<=hi))),mean_width_bps=float(np.mean(hi-lo)),mae_bps=float(np.mean(abs(a-p))),interval_score=float(np.mean(hi-lo+2/alpha*np.maximum(lo-a,0)+2/alpha*np.maximum(a-hi,0))))

def freeze():
    path=ROOT/'research/experiments_123_v1/calibration_seal.json'
    files=[Path(__file__),ROOT/'research/experiments_123_v1/plan.json',ROOT/'onchain_agent/experiments/common.py']
    hashes={str(p.relative_to(ROOT)):digest(p) for p in files}
    if path.exists():
        if json.loads(path.read_text())['hashes']!=hashes:raise ValueError('Calibration source changed after sealing')
    else:save(path,dict(frozen_at_utc=now(),hashes=hashes))

def run():
    freeze();cfg=plan()['experiment_3'];bundle,_=load_bundle();model_data=bundle['targets']['volatility'];model=model_data['models'][model_data['selected_id']]
    logs=[];sources=[];missing=[]
    for day in ['2026-11-19','2026-11-20']:
        p=ROOT/f'data/raw/events_{day}.ndjson';logs.extend(json.loads(l) for l in p.read_bytes().splitlines());sources.append(dict(path=str(p.relative_to(ROOT)),sha256=digest(p)))
    for day in cfg['collection_days']:
        path=OUTPUT/'new_period'/f'{day}.json'
        if not path.exists():raise ValueError('Finish acquisition before opening new-period results: '+day)
        r=json.loads(path.read_text())
        if not r['complete']:missing.append(day);continue
        for key in ['events','manifest']:
            if digest(r[key+'_path'])!=r[key+'_sha256']:raise ValueError('New snapshot hash changed')
        daily=[json.loads(l) for l in Path(r['events_path']).read_bytes().splitlines()]
        start=epoch(day+'T00:00:00Z')
        if any(not start<=int(l['blockTimestamp'],16)<start+86400 for l in daily):raise ValueError('Wrong UTC snapshot window')
        logs.extend(daily);sources.append(r)
    validate_logs(logs,min(int(l['blockNumber'],16) for l in logs),max(int(l['blockNumber'],16) for l in logs))
    rows,_=rows_from_logs(logs,bundle['plan'],epoch('2026-11-19T00:00:00Z'),epoch(cfg['test_end']))
    warm=[]
    with (ROOT/'reports/forecasting/eth-hourly-v1/evaluation/predictions.csv').open() as f:
        for r in csv.DictReader(f):
            if epoch(r['decision_utc'])>=epoch(cfg['warmup_start']):
                warm.append(dict(available_at=epoch(r['label_end_utc'])+cfg['label_availability_delay_seconds'],actual=float(r['volatility_actual_bps']),point=float(r['volatility_prediction_bps'])))
    calibrator=Calibrator(cfg,warm);results=[];unavailable=[]
    for row in rows:
        t=row['decision_time']
        if not epoch(cfg['test_start'])<=t<epoch(cfg['test_end']):continue
        affected=any(t-24*3600<epoch(d+'T00:00:00Z')+86400 and row['label_end']>epoch(d+'T00:00:00Z') for d in missing)
        issue=row['input_issue'] or ('incomplete_source_day' if affected else None)
        if row['targets']['volatility'] is None:issue=issue or 'unavailable_target'
        if issue:unavailable.append(dict(decision_utc=row['decision_utc'],reason=issue));calibrator.mature(t);continue
        point=float(predict(model,[row])[0]);issued=calibrator.issue(t,point,model['calibration_radius_bps'])
        actual=row['targets']['volatility'];scored=row['decision_utc'][:10] not in cfg['excluded_test_dates']
        for method,record in issued.items():
            results.append(dict(method=method,decision_utc=row['decision_utc'],label_end_utc=row['label_end_utc'],scored=scored,actual=actual,**record))
        calibrator.observe_later(row['label_end'],actual,point,issued)
    summaries={};rng=np.random.default_rng(cfg['seed'])
    for method in cfg['methods']:
        selected=[r for r in results if r['method']==method and r['scored']]
        days=sorted({r['decision_utc'][:10] for r in selected});by_day={d:[r for r in selected if r['decision_utc'].startswith(d)] for d in days}
        daily={d:metrics(rr) for d,rr in by_day.items()};summary=metrics(selected)
        summary.update(daily=daily,worst_daily_coverage=min((m['coverage'] for m in daily.values() if m['n']),default=None))
        boot=[metrics([r for d in rng.choice(days,size=len(days),replace=True) for r in by_day[d]]) for _ in range(cfg['bootstrap_repetitions'])] if days else []
        summary['day_block_bootstrap_95pct']={key:[float(np.quantile([b[key] for b in boot],q)) for q in [.025,.975]] for key in ['coverage','mean_width_bps','mae_bps','interval_score']} if boot else {}
        summaries[method]=summary
    out=OUTPUT/'calibration';save(out/'predictions.json',results)
    save(out/'summary.json',dict(created_at_utc=now(),methods=summaries,planned_hours=216,planned_scored_hours=168,excluded_test_dates=cfg['excluded_test_dates'],unavailable=unavailable,missing_source_days=missing,sources=sources,
         interpretation='Chronological retrospective replay. 900-second label delay is an assumed availability buffer, not measured historical finality. Seven scored days and dependent observations limit inference; no retuning or point-model changes.'))
    print(json.dumps(summaries,ensure_ascii=False),flush=True)

if __name__=='__main__':
    import sys
    freeze() if len(sys.argv)>1 and sys.argv[1]=='freeze' else run()
