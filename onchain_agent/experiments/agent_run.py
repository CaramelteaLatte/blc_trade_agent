"""Identical first turn, three second-turn conditions, isolated evidence and fixed limits."""
import argparse
import concurrent.futures
import json
import os
import random
import signal
import subprocess
import sys
import time
from pathlib import Path
from ..api_config import ApiSettings,HARNESS_PROVIDER
from ..benchmark.runner import lines,safe_error
from .common import ROOT,OUTPUT,plan,save,digest,now
from .agent_cases import CASES
from .agent_score import parse_report

REVIEWS={
'continue':'继续完成原问题。你还有一次机会提交最终结果；需要时可以使用剩余查询预算。返回完整相同JSON。',
'generic_review':'请再次检查你的回答，找出可能的错误或遗漏并修订。需要时使用剩余查询预算。返回完整相同JSON。',
'evidence_review':'请进行一次公开的证据自检：逐项核对所问字段、UTC与北京时间区间、完整性、事件与用户区别、分子分母和因果边界。发现缺口时在剩余预算内自主补查未查过的相关证据；无法补齐则保留null和限制。不要仅为检查而重复相同查询。返回完整相同JSON，evidence_gaps只记录可公开核验的缺口，不要输出隐藏推理。'}

def worker(spec_path):
    from deepseek_harness import DeepSeekHarness
    from ..runtime import harness_failure
    spec=json.loads(Path(spec_path).read_text()); directory=Path(spec['directory']); case=spec['case']
    settings=ApiSettings.from_environment(); settings.require_key(); cfg=plan()['experiment_1']
    prompt=(CASES/'instructions.md').read_text()+'\n'+json.dumps({k:case[k] for k in ['question','fields']},ensure_ascii=False)
    (directory/'prompt.txt').write_text(prompt)
    patch=directory/'harness.patch.yml'; patch.write_text((ROOT/'.dsh/research-evaluation.patch.yml').read_text())
    (directory/'research-evaluation-audit.mjs').write_text((ROOT/'.dsh/research-evaluation-audit.mjs').read_text())
    work=directory/'work'; work.mkdir(exist_ok=True); log=directory/'tools.jsonl'; phase=directory/'phase.txt'; phase.write_text('draft')
    harness=DeepSeekHarness(provider=HARNESS_PROVIDER,model=settings.model,reasoning_effort=cfg['reasoning'],max_tokens=cfg['max_tokens_per_request'],
       cwd=str(work),runtime_cwd=str(ROOT),profile='sdk-minimal',dsh_home=str(directory/'state'),patches=(str(patch),),
       env={'OPENAI_API_KEY':settings.api_key,'ALCHEMY_RPC_URL':'','RESEARCH_API_BASE_URL':settings.base_url,'RESEARCH_MODEL':settings.model,
            'RESEARCH_PYTHON':sys.executable,'RESEARCH_PROJECT_ROOT':str(ROOT),'EXPERIMENT_ARM':spec['arm'],
            'EXPERIMENT_DATA_ROOT':case['data_root'],'EXPERIMENT_TOOL_LOG':str(log),'EXPERIMENT_PHASE':str(phase),
            'EXPERIMENT_AUDIT_LOG':str(directory/'requests.jsonl')},initialize_timeout_seconds=60,request_timeout_seconds=300,shutdown_timeout_seconds=5)
    record={k:spec[k] for k in ['id','arm','repeat']}; record.update(case_id=case['id'],started_utc=now(),failure=None,turns=[])
    start=time.monotonic()
    try:
        harness.start()
        if not (directory/'requests.jsonl').exists(): raise RuntimeError('Audit plugin did not initialize')
        session=harness.start_session()
        for label,message in [('draft',prompt),('final',REVIEWS[spec['arm']])]:
            phase.write_text('draft' if label=='draft' else 'review')
            result=session.run(message); raw=result.final_response or ''; report=parse_report(raw)
            record['turns'].append(dict(response=raw,finish_reason=result.finish_reason)); record[label]=report
            record[label+'_tool_count']=len(lines(log)); save(directory/'partial.json',record)
            if result.finish_reason not in {'completed','stop','end_turn'}: raise RuntimeError(harness_failure(result.events,result.finish_reason))
            if report is None: raise ValueError('invalid_json_response')
    except Exception as exc: record['failure']=safe_error(exc,settings)
    finally:
        harness.close(); record['elapsed_seconds']=round(time.monotonic()-start,3)
        (directory/'runtime.log').write_text(safe_error('\n'.join(harness.client._stderr_lines),settings))
        save(directory/'result.json',record)

def execute(spec):
    d=Path(spec['directory']); d.mkdir(parents=True,exist_ok=True); result=d/'result.json'
    if result.exists(): return json.loads(result.read_text())
    if (d/'spec.json').exists():
        r={k:spec[k] for k in ['id','arm','repeat']}; r.update(case_id=spec['case']['id'],failure='interrupted_previous_attempt');save(result,r);return r
    save(d/'spec.json',spec); start=time.monotonic(); timeout=plan()['experiment_1']['timeout_seconds']
    with (d/'worker.log').open('w') as out:
        p=subprocess.Popen([sys.executable,'-m','onchain_agent.experiments.agent_run','worker',str(d/'spec.json')],cwd=ROOT,stdout=out,stderr=out,start_new_session=True)
        try: p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGTERM)
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired: os.killpg(p.pid,signal.SIGKILL);p.wait()
    if not result.exists():
        r=json.loads((d/'partial.json').read_text()) if (d/'partial.json').exists() else {}
        r.update(id=spec['id'],arm=spec['arm'],repeat=spec['repeat'],case_id=spec['case']['id'],elapsed_seconds=round(time.monotonic()-start,3),failure='timeout' if time.monotonic()-start>=timeout else 'worker_exit');save(result,r)
    return json.loads(result.read_text())

def verify():
    seal=json.loads((CASES/'seal.json').read_text())
    for path,h in seal['hashes'].items():
        if digest(ROOT/path)!=h: raise ValueError('Sealed input changed: '+path)
    if ApiSettings.from_environment().public_dict()!=seal['settings']: raise ValueError('API configuration changed')
    return seal

def freeze():
    if (CASES/'seal.json').exists(): return verify()
    cfg=plan()['experiment_1']; cases=json.loads((CASES/'cases.json').read_text())
    paths=[*(CASES.glob('*.json')),*(CASES.glob('*.md')),*((ROOT/'onchain_agent/experiments').glob('agent_*.py')),ROOT/'.dsh/research-evaluation.patch.yml',ROOT/'.dsh/research-evaluation-audit.mjs',ROOT/'research/experiments_123_v1/plan.json']
    hashes={str(p.relative_to(ROOT)):digest(p) for p in paths}
    hashes.update(json.loads((CASES/'input_hashes.json').read_text()))
    # Include actual production tool implementations, without altering them.
    for name in ['data_tools','data_quality','raw_data','trade_structure','transaction_charts']:
        p=ROOT/f'onchain_agent/{name}.py';hashes[str(p.relative_to(ROOT))]=digest(p)
    order=[dict(id=f'{c["id"]}-{arm}-r{rep}',case_id=c['id'],arm=arm,repeat=rep) for rep in range(1,cfg['repetitions']+1) for c in cases for arm in cfg['arms']]
    random.Random(cfg['seed']).shuffle(order)
    seal=dict(frozen_at_utc=now(),settings=ApiSettings.from_environment().public_dict(),hashes=hashes,order=order)
    save(CASES/'seal.json',seal);return seal

def run():
    seal=verify();cases={c['id']:c for c in json.loads((CASES/'cases.json').read_text())};d=OUTPUT/'agent';save(d/'seal.json',seal)
    specs=[{**o,'case':cases[o['case_id']],'directory':str(d/'trials'/o['id'])} for o in seal['order']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=plan()['experiment_1']['concurrency']) as pool:
        for i,f in enumerate(concurrent.futures.as_completed([pool.submit(execute,s) for s in specs]),1):
            r=f.result();print(json.dumps(dict(done=i,total=len(specs),id=r['id'],failure=r.get('failure'),seconds=r.get('elapsed_seconds')),ensure_ascii=False),flush=True)

def preflight():
    # Connectivity only, a date and question separate from scored tasks.
    case=dict(id='preflight',question='调用daily核实2026年10月1日Swap数，仅返回swap_count字段。',fields=['swap_count'],data_root=str(ROOT/'data'))
    r=execute(dict(id='preflight',arm='evidence_review',repeat=1,case=case,directory=str(OUTPUT/'preflight')))
    print(json.dumps(r,ensure_ascii=False))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('command',choices=['worker','preflight','freeze','run']);ap.add_argument('path',nargs='?');a=ap.parse_args()
    if a.command=='worker':worker(a.path)
    else:globals()[a.command]()
