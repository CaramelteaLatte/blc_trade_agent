"""Fresh-session trials, fixed order/budgets and resumable external deadlines."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import random
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from ..api_config import ApiSettings, HARNESS_PROVIDER
from .build import ROOT, SUITE, dump
from .scoring import parse_report


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def normalize(arguments):
    return dict(operation=arguments.get("operation"),groups=arguments.get("groups"),
                limit=arguments.get("limit",3),row_id=arguments.get("row_id",""))


def fingerprint(arguments):
    return json.dumps(normalize(arguments),sort_keys=True)


def safe_error(exc, settings):
    message=str(exc)
    for secret in [settings.api_key,os.environ.get("ALCHEMY_RPC_URL")]:
        if secret: message=message.replace(secret,"[REDACTED]")
    return message[:1800]


def worker(spec_path):
    from deepseek_harness import DeepSeekHarness
    from ..runtime import harness_failure
    from .server import invoke

    spec=json.loads(Path(spec_path).read_text())
    directory=Path(spec["directory"])
    settings=ApiSettings.from_environment(); settings.require_key()
    protocol=json.loads((SUITE/"protocol.json").read_text())
    packet=json.loads(Path(spec["packet_path"]).read_text())
    arm=spec["arm"]
    prompt=(SUITE/"instructions.md").read_text()+"\nArm: "+arm+"\n"+json.dumps(
        {"question":spec["case"]["question"],"requested_groups":spec["case"]["groups"],
         "requested_fields":spec["case"]["fields"],"packet":packet},ensure_ascii=False)
    (directory/"prompt.txt").write_text(prompt)
    overlay=(ROOT/".dsh/benchmark.patch.yml").read_text()
    if arm=="A": overlay=overlay.split("# Tool plugin omitted")[0]
    patch=directory/"harness.patch.yml"; patch.write_text(overlay)
    (directory/"benchmark-audit.mjs").write_text((ROOT/".dsh/benchmark-audit.mjs").read_text())
    work=directory/"work"; work.mkdir(exist_ok=True)
    log=directory/"tools.jsonl"
    harness=DeepSeekHarness(provider=HARNESS_PROVIDER,model=settings.model,reasoning_effort=protocol["reasoning_effort"],
        max_tokens=protocol["max_output_tokens_per_request"],cwd=str(work),runtime_cwd=str(ROOT),profile="sdk-minimal",
        dsh_home=str(directory/"state"),patches=(str(patch),),
        env={"OPENAI_API_KEY":settings.api_key,"ALCHEMY_RPC_URL":"", "RESEARCH_API_BASE_URL":settings.base_url,
             "RESEARCH_MODEL":settings.model,"RESEARCH_PYTHON":sys.executable,"RESEARCH_PROJECT_ROOT":str(ROOT),
             "BENCHMARK_ARM":arm,"BENCHMARK_PACKET":spec["packet_path"],"BENCHMARK_TOOL_LOG":str(log),
             "BENCHMARK_AUDIT_LOG":str(directory/"requests.jsonl")},
        initialize_timeout_seconds=60,request_timeout_seconds=300,shutdown_timeout_seconds=5)
    started=time.monotonic()
    record=dict(id=spec["id"],arm=arm,case_id=spec["case"]["id"],repeat=spec["repeat"],
                started_utc=datetime.now(timezone.utc).isoformat(),settings=settings.public_dict(),turns=[],reviews=[],failure=None)
    def turn(message):
        result=session.run(message)
        raw=result.final_response or ""
        report=parse_report(raw)
        record["turns"].append(dict(response=raw,report=report,finish_reason=result.finish_reason))
        dump(directory/"partial.json",record)
        if result.finish_reason not in {"completed","stop","end_turn"}:
            raise RuntimeError(harness_failure(result.events,result.finish_reason))
        if report is None: raise ValueError("invalid_json_response")
        return report
    try:
        harness.start()
        if not (directory/"requests.jsonl").exists():
            raise RuntimeError("Benchmark audit plugin did not initialize")
        session=harness.start_session()
        current=turn(prompt)
        record["draft"]=current
        if arm=="C":
            # A mandatory public evidence review, without any reference answers or grader feedback.
            current=turn("请对刚才的草稿做一次证据自检：核对所问字段、统计口径、数据质量和结论边界。只用原始 packet 与已有工具证据。返回完整相同 JSON；发现可补的证据缺口时列出最多两条未执行过的 follow_up_queries，否则为空。不要输出隐藏推理。")
            for review_round in range(protocol["max_review_rounds"]):
                proposals=current.get("follow_up_queries",[])
                if not isinstance(proposals,list): break
                prior={fingerprint(item["arguments"]) for item in lines(log)}
                observations=[]; rejected=[]
                for proposal in proposals[:protocol["max_queries_per_review"]]:
                    if not isinstance(proposal,dict) or not isinstance(proposal.get("arguments"),dict):
                        rejected.append("invalid_query"); continue
                    args=normalize(proposal["arguments"])
                    key=fingerprint(args)
                    if key in prior:
                        rejected.append("duplicate_query"); continue
                    if len(lines(log))>=protocol["max_tool_calls_per_trial"]:
                        rejected.append("tool_budget_exhausted"); continue
                    prior.add(key)
                    observations.append(dict(arguments=args,result=invoke(packet,log,args,origin="self_review")))
                record["reviews"].append(dict(round=review_round+1,observations=observations,rejected=rejected))
                if not observations: break
                final_round=review_round+1==protocol["max_review_rounds"]
                current=turn("自检补查结果："+json.dumps(observations,ensure_ascii=False)+
                    "\n根据原始问题和证据，返回完整 JSON。"+("已达到自检轮数上限，follow_up_queries 必须为空。" if final_round else "仍有可补证据缺口时可提出最多两条新查询。"))
        record["final"]=current
    except Exception as exc:
        record["failure"]=safe_error(exc,settings)
    finally:
        harness.close()
        (directory/"runtime.log").write_text(safe_error("\n".join(harness.client._stderr_lines),settings))
        record["elapsed_seconds"]=round(time.monotonic()-started,3)
        dump(directory/"result.json",record)


def source_paths():
    return sorted(set([*SUITE.glob("*.json"),*SUITE.glob("*.md"),*SUITE.glob("packets/*.json"),
        * (ROOT/"onchain_agent/benchmark").glob("*.py"),ROOT/".dsh/benchmark.patch.yml",ROOT/".dsh/benchmark-audit.mjs"])
        - {SUITE/"seal.json"})


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze():
    if (SUITE/"seal.json").exists(): raise RuntimeError("Already sealed")
    settings=ApiSettings.from_environment(); settings.require_key()
    protocol=json.loads((SUITE/"protocol.json").read_text())
    cases=json.loads((SUITE/"cases.json").read_text())
    order=[dict(id=f'{case["id"]}-{arm}-r{rep}',case_id=case["id"],arm=arm,repeat=rep)
           for rep in range(1,protocol["repetitions"]+1) for case in cases for arm in "ABC"]
    random.Random(protocol["run_order_seed"]).shuffle(order)
    dump(SUITE/"seal.json",dict(frozen_at_utc=datetime.now(timezone.utc).isoformat(),protocol_version=protocol["version"],
        settings=settings.public_dict(),python=sys.version, sdk=version("deepseek-harness-sdk"),runtime=version("deepseek-harness-runtime-bin"),
        hashes={str(p.relative_to(ROOT)):digest(p) for p in source_paths()},order=order))


def verify_seal():
    seal=json.loads((SUITE/"seal.json").read_text())
    bad=[path for path,h in seal["hashes"].items() if not (ROOT/path).exists() or digest(ROOT/path)!=h]
    if bad: raise RuntimeError("Sealed inputs/code changed: "+", ".join(bad))
    if ApiSettings.from_environment().public_dict()!=seal["settings"]:
        raise RuntimeError("API routing differs from sealed protocol")
    return seal


def execute(spec, timeout):
    directory=Path(spec["directory"]); directory.mkdir(parents=True,exist_ok=True)
    if (directory/"result.json").exists(): return json.loads((directory/"result.json").read_text())
    if (directory/"spec.json").exists():
        # Interrupted trials are failures, not eligible for an advantageous rerun.
        result={**{k:spec[k] for k in ("id","arm","repeat")},"case_id":spec["case"]["id"],
                "failure":"interrupted_previous_attempt","elapsed_seconds":None}
        dump(directory/"result.json",result); return result
    dump(directory/"spec.json",spec)
    start=time.monotonic()
    with (directory/"worker.log").open("w") as output:
        process=subprocess.Popen([sys.executable,"-m","onchain_agent.benchmark.runner","worker",str(directory/"spec.json")],
                                 cwd=ROOT,stdout=output,stderr=output,start_new_session=True)
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGTERM)
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL); process.wait()
    result_path=directory/"result.json"
    if not result_path.exists():
        result=json.loads((directory/"partial.json").read_text()) if (directory/"partial.json").exists() else {}
        result.update(id=spec["id"],arm=spec["arm"],case_id=spec["case"]["id"],repeat=spec["repeat"],
                      elapsed_seconds=round(time.monotonic()-start,3),failure="timeout" if time.monotonic()-start>=timeout else "worker_exit")
        dump(result_path,result)
    return json.loads(result_path.read_text())


def preflight(destination):
    destination=destination.resolve(); destination.mkdir(parents=True,exist_ok=True)
    packet=dict(id="packet:preflight",groups={"X":{"collection_complete":True}},rows=[
        dict(id="X001",group="X",timestamp_utc="2000-01-01T00:00:00Z",transaction_hash="0xsynthetic1",block_number=1,log_index=1,amount0_raw="12000000",amount1_raw="-1000"),
        dict(id="X002",group="X",timestamp_utc="2000-01-01T01:00:00Z",transaction_hash="0xsynthetic2",block_number=2,log_index=1,amount0_raw="-3000000",amount1_raw="1000")])
    dump(destination/"packet.json",packet)
    case=dict(id="preflight",question="Compute volume_usdc and swap_count. In tool arms call analyze totals at least once to verify tool connectivity.",groups=["X"],fields=["volume_usdc","swap_count"])
    for arm in "ABC":
        result=execute(dict(id="preflight-"+arm,arm=arm,repeat=1,case=case,packet_path=str(destination/"packet.json"),directory=str(destination/arm)),180)
        print(json.dumps({"arm":arm,"failure":result.get("failure"),"final":result.get("final"),"elapsed":result.get("elapsed_seconds")},ensure_ascii=False),flush=True)


def run(destination, concurrency=2):
    seal=verify_seal()
    protocol=json.loads((SUITE/"protocol.json").read_text())
    cases={c["id"]:c for c in json.loads((SUITE/"cases.json").read_text())}
    destination=destination.resolve(); destination.mkdir(parents=True,exist_ok=True)
    saved=destination/"seal.json"
    if saved.exists() and json.loads(saved.read_text())!=seal: raise RuntimeError("Existing results have another seal")
    dump(saved,seal)
    specs=[dict(id=item["id"],arm=item["arm"],repeat=item["repeat"],case=cases[item["case_id"]],
                packet_path=str(SUITE/"packets"/f'{item["case_id"]}.json'),directory=str(destination/"trials"/item["id"])) for item in seal["order"]]
    done=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures={pool.submit(execute,s,protocol["trial_timeout_seconds"]):s for s in specs}
        for future in concurrent.futures.as_completed(futures):
            result=future.result(); done+=1
            print(json.dumps(dict(done=done,total=len(specs),id=result["id"],failure=result.get("failure"),seconds=result.get("elapsed_seconds")),ensure_ascii=False),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["worker","preflight","freeze","run"])
    parser.add_argument("path",nargs="?",type=Path)
    parser.add_argument("--concurrency",type=int,default=2,choices=[1,2])
    args=parser.parse_args()
    if args.command=="freeze": freeze()
    elif args.command=="worker": worker(args.path)
    elif args.command=="preflight": preflight(args.path)
    else: run(args.path,args.concurrency)


if __name__=="__main__": main()
