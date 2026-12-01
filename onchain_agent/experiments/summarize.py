"""Export complete experiment results and blinded prose review cards."""
import csv
import json
import random
import statistics
from collections import Counter
from pathlib import Path
from .common import ROOT,OUTPUT,save,now,plan
from .agent_cases import CASES
from .agent_score import grade
from ..benchmark.runner import lines

DOCS=ROOT/'docs/experiments_123'

def csv_file(path,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not rows:return
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=keys);writer.writeheader();writer.writerows(rows)

def agent_summary(require_complete=True):
    from .agent_run import verify
    seal=verify();cases={c['id']:c for c in json.loads((CASES/'cases.json').read_text())};refs=json.loads((CASES/'reference.json').read_text())
    results=[];cards=[];rows=[];missing=[]
    for item in seal['order']:
        d=OUTPUT/'agent/trials'/item['id'];p=d/'result.json'
        if not p.exists():missing.append(item['id']);continue
        result=json.loads(p.read_text());tools=lines(d/'tools.jsonl');requests=lines(d/'requests.jsonl');n=result.get('draft_tool_count',0)
        draft=grade(result.get('draft'),refs[item['case_id']],tools[:n]);final=grade(result.get('final'),refs[item['case_id']],tools,result.get('failure'))
        seen={t['key'] for t in tools[:n]};follow=[]
        for t in tools[n:]:
            if t['key'] not in seen and t['result'].get('status')=='ok':follow.append(t)
            seen.add(t['key'])
        usage=[r['usage'] for r in requests if r['type']=='usage']
        both=result.get('draft') is not None and result.get('final') is not None and not result.get('failure')
        record={**item,'category':cases[item['case_id']]['category'],'failure':result.get('failure'),'seconds':result.get('elapsed_seconds'),
                'draft':draft,'final':final,'tool_calls':len(tools),'review_tool_calls':len(tools)-n,'new_successful_review_queries':len(follow),
                'llm_requests':sum(r['type']=='request' for r in requests),'reported_total_tokens':sum(u.get('totalTokens',0) for u in usage),
                'reported_output_tokens':sum(u.get('outputTokens',0) for u in usage),'reported_cache_read_tokens':sum(u.get('cacheReadTokens',0) for u in usage),
                'paired_completed':both,'fields_fixed':sum(not draft['fields'][k] and final['fields'][k] for k in final['fields']) if both else None,
                'fields_regressed':sum(draft['fields'][k] and not final['fields'][k] for k in final['fields']) if both else None}
        results.append(record)
        rows.append({k:v for k,v in record.items() if k not in {'draft','final'}}|{prefix+'_'+k:v for prefix,g in [('draft',draft),('final',final)] for k,v in g.items() if k!='fields'})
        cards.append(dict(trial_id=item['id'],question=cases[item['case_id']]['question'],requested_fields=cases[item['case_id']]['fields'],draft=result.get('draft'),final=result.get('final'),failure=result.get('failure'),
                          evidence=[dict(operation=t['operation'],arguments=t['arguments'],phase=t['phase'],result={k:v for k,v in t['result'].items() if k!='facts'}) for t in tools]))
    if require_complete and missing:raise ValueError(f'{len(missing)} scheduled trials still missing')
    summaries={}
    for arm in plan()['experiment_1']['arms']:
        rr=[r for r in results if r['arm']==arm];finished=[r for r in rr if not r['failure']];paired=[r for r in rr if r['paired_completed']]
        if not rr:continue
        summaries[arm]=dict(scheduled=54,recorded=len(rr),completed=len(finished),failures=len(rr)-len(finished),
            correct_fields=sum(r['final']['correct'] for r in rr),required_fields=sum(r['final']['required'] for r in rr),task_pass=sum(r['final']['task_pass'] for r in rr),
            draft_correct_fields=sum(r['draft']['correct'] for r in rr),draft_task_pass=sum(r['draft']['task_pass'] for r in rr),
            median_seconds=statistics.median(r['seconds'] for r in finished if r['seconds'] is not None) if finished else None,
            median_tools=statistics.median(r['tool_calls'] for r in finished) if finished else None,
            total_tools=sum(r['tool_calls'] for r in rr),new_successful_review_queries=sum(r['new_successful_review_queries'] for r in rr),
            trials_with_new_review_queries=sum(r['new_successful_review_queries']>0 for r in rr),fields_fixed=sum(r['fields_fixed'] for r in paired),fields_regressed=sum(r['fields_regressed'] for r in paired),
            paired_completed=len(paired),reported_total_tokens=sum(r['reported_total_tokens'] for r in rr),
            categories={c:dict(trials=sum(r['category']==c for r in rr),task_pass=sum(r['category']==c and r['final']['task_pass'] for r in rr),correct_fields=sum(r['final']['correct'] for r in rr if r['category']==c),required_fields=sum(r['final']['required'] for r in rr if r['category']==c)) for c in ['routine','multistep','insufficient']})
    out=DOCS/'results';save(out/'agent_summary.json',dict(created_at_utc=now(),arms=summaries,missing=missing,limitations='Structured answer/status/reference checks only. Reference-ID validity does not prove prose entailment. Full-day case adapter, not unmodified production controller. Equal maximum budgets, not equal realized compute. Repetitions share the same 18 cases.'))
    save(out/'agent_scores.json',results);csv_file(out/'agent_trials.csv',rows)
    rng=random.Random(20261130);rng.shuffle(cards);key=[]
    for i,card in enumerate(cards,1):
        key.append(dict(card_id=f'blind-{i:03}',trial_id=card.pop('trial_id')));card['card_id']=f'blind-{i:03}'
        # Empty human ratings, never auto-populated with simulated reviewers.
        card['human_review']={k:None for k in ['supported_prose','causal_overclaim','identity_overclaim','coverage_overclaim','missed_question','reviewer','notes']}
    save(out/'blinded_review_cards.json',cards);save(out/'review_unblinding_key.json',key)
    save(out/'cases.json',list(cases.values()));save(out/'reference.json',refs)
    return summaries

def export_other():
    for part in ['corruption','calibration']:
        source=OUTPUT/part
        if not (source/'summary.json').exists():continue
        value=json.loads((source/'summary.json').read_text());save(DOCS/'results'/f'{part}_summary.json',value)
        name='records' if part=='corruption' else 'predictions';rows=json.loads((source/f'{name}.json').read_text());csv_file(DOCS/'results'/f'{part}_{name}.csv',rows)
    for path in (ROOT/'research/experiments_123_v1').glob('*.json'):save(DOCS/'protocol'/path.name,json.loads(path.read_text()))
    save(DOCS/'protocol/agent_seal.json',json.loads((CASES/'seal.json').read_text()))

if __name__=='__main__':
    import sys
    print(json.dumps(agent_summary(require_complete='--partial' not in sys.argv),ensure_ascii=False));export_other()
