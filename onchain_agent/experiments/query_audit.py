"""Post-run descriptive evidence overlap; not a new success metric."""
import json
from collections import Counter
from .common import ROOT,OUTPUT,save,now
from ..benchmark.runner import lines


def main():
    records=[]
    for d in sorted((OUTPUT/'agent/trials').iterdir()):
        if not (d/'result.json').exists():continue
        r=json.loads((d/'result.json').read_text());tools=lines(d/'tools.jsonl');n=r.get('draft_tool_count',0)
        prior_hashes={s.get('sha256') for t in tools[:n] for s in t['result'].get('source_refs',[]) if s.get('sha256')}
        for t in tools[n:]:
            hashes={s.get('sha256') for s in t['result'].get('source_refs',[]) if s.get('sha256')}
            records.append(dict(trial_id=r['id'],arm=r['arm'],operation=t['operation'],arguments=t['arguments'],tool_status=t['result'].get('status'),
                       exact_duplicate=t['result'].get('duplicate_query',False),referenced_source_hashes=len(hashes),new_source_hashes=len(hashes-prior_hashes)))
            prior_hashes.update(hashes)
    summary={arm:dict(second_stage_attempts=sum(r['arm']==arm for r in records),operations=dict(Counter(r['operation'] for r in records if r['arm']==arm)),attempts_with_new_source_hashes=sum(r['arm']==arm and r['new_source_hashes']>0 for r in records)) for arm in ['continue','generic_review','evidence_review']}
    save(ROOT/'docs/experiments_123/results/query_audit.json',dict(created_at_utc=now(),summary=summary,records=records,
         limitation='Descriptive post-run source-hash overlap. A new computation over an old source can add useful evidence; an identical hash set does not prove a query is redundant. Failed queries can still establish a data gap. Not used to tune tasks or replace registered scoring.'))
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
