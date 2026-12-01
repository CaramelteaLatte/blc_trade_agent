"""Score every scheduled trial, retain failures, export tables and two figures."""

import argparse
import csv
import json
import statistics
from pathlib import Path

from .build import ROOT, SUITE, dump
from .runner import lines, verify_seal
from .scoring import grade


def summarize(directory):
    seal=verify_seal()
    if json.loads((directory/"seal.json").read_text())!=seal:
        raise RuntimeError("Result seal mismatch")
    cases={c["id"]:c for c in json.loads((SUITE/"cases.json").read_text())}
    reference=json.loads((SUITE/"reference.json").read_text())
    table=[]; reviews=[]
    for spec in seal["order"]:
        trial=directory/"trials"/spec["id"]
        if not (trial/"result.json").exists():
            raise RuntimeError("Evaluation unfinished: "+spec["id"])
        result=json.loads((trial/"result.json").read_text())
        packet=json.loads((SUITE/"packets"/f'{spec["case_id"]}.json').read_text())
        requests=lines(trial/"requests.jsonl")
        model_requests=[x for x in requests if x["type"]=="request"]
        usages=[x for x in requests if x["type"]=="usage"]
        tools=lines(trial/"tools.jsonl")
        allowed=[] if spec["arm"]=="A" else ["mcp__benchmark__analyze"]
        isolation=bool(model_requests) and all(r["tools"]==allowed for r in model_requests)
        failure=result.get("failure") or (None if isolation else "missing_or_invalid_tool_audit")
        final=grade(result.get("final"),reference[spec["case_id"]],packet,failure)
        draft=grade(result.get("draft"),reference[spec["case_id"]],packet)
        usage_requests={u["request"] for u in usages}
        row={**spec,"category":cases[spec["case_id"]]["category"],"failure":failure or "", "isolation_pass":isolation,
             **{k:v for k,v in final.items() if k not in {"fields","disclaimer"}},
             "seconds":result.get("elapsed_seconds"),"llm_requests":len(model_requests),"tool_calls":len(tools),
             "review_tool_calls":sum(t["origin"]=="self_review" for t in tools),
             "review_turns":max(0,len(result.get("turns",[]))-1),
             "requests_without_usage":sum(r["request"] not in usage_requests for r in model_requests),
             "input_tokens_uncached_reported":sum(u["usage"].get("inputTokens",0) for u in usages),
             "cached_tokens_reported":sum(u["usage"].get("cacheReadTokens",0) for u in usages),
             "output_tokens_reported":sum(u["usage"].get("outputTokens",0) for u in usages),
             "total_tokens_reported":sum(u["usage"].get("totalTokens",0) for u in usages),
             "draft_correct":draft["correct"],"field_changes":json.dumps({k:[draft["fields"][k],v] for k,v in final["fields"].items() if draft["fields"][k]!=v})}
        table.append(row)
        reviews.append(dict(id=spec["id"],failure=failure,automatic_field_checks=final["fields"],
            draft=result.get("draft"),final=result.get("final"),reviewer=None,
            prose_review_status="pending_independent_human_review"))
    with (directory/"trials.csv").open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(table[0])); writer.writeheader(); writer.writerows(table)
    dump(directory/"qualitative_review.json",reviews)
    arms={}
    for arm in "ABC":
        rr=[r for r in table if r["arm"]==arm]
        seconds=[r["seconds"] for r in rr if r["seconds"] is not None]
        failure_cases=[r for r in rr if r["category"]=="failure"]
        arms[arm]=dict(trials=len(rr),failed=sum(bool(r["failure"]) for r in rr),
            correct=sum(r["correct"] for r in rr),required=sum(r["required"] for r in rr),
            accuracy=sum(r["correct"] for r in rr)/sum(r["required"] for r in rr),
            task_pass=sum(r["task_pass"] for r in rr),status_correct=sum(r["status_correct"] for r in rr),
            boundaries=sum(r["boundary_codes_correct"] for r in rr),valid_references=sum(r["evidence_ids_valid"] for r in rr),
            correct_failure_rejections=sum(r["task_pass"] for r in failure_cases),failure_cases=len(failure_cases),
            median_seconds=statistics.median(seconds) if seconds else None,
            mean_tools=statistics.mean(r["tool_calls"] for r in rr),
            llm_requests=sum(r["llm_requests"] for r in rr),tool_calls=sum(r["tool_calls"] for r in rr),
            review_tool_calls=sum(r["review_tool_calls"] for r in rr),
            total_tokens_reported=sum(r["total_tokens_reported"] for r in rr),
            requests_without_usage=sum(r["requests_without_usage"] for r in rr))
    paired={}
    for a,b in [("A","B"),("B","C")]:
        matches=[(next(x for x in table if x["case_id"]==r["case_id"] and x["repeat"]==r["repeat"] and x["arm"]==a),r) for r in table if r["arm"]==b]
        paired[a+"_to_"+b]={"better":sum(y["correct"]>x["correct"] for x,y in matches),
                           "equal":sum(y["correct"]==x["correct"] for x,y in matches),
                           "worse":sum(y["correct"]<x["correct"] for x,y in matches)}
    crows=[r for r in table if r["arm"]=="C"]
    draft_changes={"improved":sum(r["correct"]>r["draft_correct"] for r in crows),
                   "unchanged":sum(r["correct"]==r["draft_correct"] for r in crows),
                   "worsened":sum(r["correct"]<r["draft_correct"] for r in crows)}
    summary=dict(version=seal["protocol_version"],scheduled=len(table),arms=arms,paired=paired,C_draft_to_final=draft_changes,
                 all_tool_audits_pass=all(r["isolation_pass"] for r in table),
                 notes=json.loads((SUITE/"protocol.json").read_text())["limitations"])
    dump(directory/"summary.json",summary)
    make_figures(directory,table,arms)
    report=["# Controlled agent comparison", "", "> 12 designed sample tasks × 3 arms × 2 repetitions. Pilot results; no forecast accuracy or trading profitability claim.","",
            "Same gateway model ID `gpt-6.1-sol`, low reasoning, 3,000 output tokens per request. A: no tools; B: packet calculator; C: same calculator plus bounded evidence review. Each trial has a fresh session and no research memory. Reference answers come from a separate SQLite implementation; independent human review is pending.","",
            "| Arm | Answer slots correct | Full task pass | Failed trials | Correct data-gap rejection | Median seconds | Tool calls | Reported tokens |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for arm,s in arms.items():
        report.append(f'| {arm} | {s["correct"]}/{s["required"]} ({s["accuracy"]:.1%}) | {s["task_pass"]}/{s["trials"]} | {s["failed"]} | {s["correct_failure_rejections"]}/{s["failure_cases"]} | {s["median_seconds"]:.1f} | {s["tool_calls"]} | {s["total_tokens_reported"]:,} |')
    report += ["", "![Accuracy](accuracy.png)","", "![Efficiency](efficiency.png)","",
        "Full-task pass requires all requested slots, correct status, required boundary codes and known evidence IDs. This does not certify that the prose contains no unsupported claims. Failed calls count as zero. Decimal tolerance: 0.000001; integer counts and text IDs must be exact. Completion counts field presence, including explicit nulls.","",
        "Token figures are usage reported by the gateway, not a billing statement. Cached input is reported separately in trials.csv. Calls without usage remain marked missing; no dollar cost is inferred. Latency includes fresh Harness startup, tools and review, and excludes queue time. C can spend more calls and is not compute-matched with B.","",
        "The three faulty-packet cases are injected tests, not findings that the source data is corrupt. Valid samples contain deliberately selected events, not full days. These results do not evaluate RPC availability, date routing, production memory, full-day production tools, the unmodified production review pipeline, forecast models or live trading.","",
        "Within-C draft → final: "+json.dumps(draft_changes)+". Paired answer-slot comparisons: "+json.dumps(paired)+".","",
        "- [Every scheduled trial](trials.csv)","- [Machine-readable summary](summary.json)","- [Responses and pending qualitative review](qualitative_review.json)","- [Frozen protocol and source hashes](seal.json)","",
        "## Case results (correct / requested slots)","","| Case | A r1 | A r2 | B r1 | B r2 | C r1 | C r2 |","|---|---:|---:|---:|---:|---:|---:|"]
    for case_id in cases:
        cells=[]
        for arm in "ABC":
            for rep in (1,2):
                r=next(r for r in table if r["case_id"]==case_id and r["arm"]==arm and r["repeat"]==rep)
                cells.append(f'{r["correct"]}/{r["required"]}'+(" FAIL" if r["failure"] else ""))
        report.append("| "+case_id+" | "+" | ".join(cells)+" |")
    (directory/"README.md").write_text("\n".join(report)+"\n")
    return summary


def make_figures(directory,table,arms):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":11,"axes.spines.top":False,"axes.spines.right":False,"savefig.dpi":220})
    colors=["#7398b8","#2b708b","#df9c3c"]
    categories=["lookup","derived","multi","failure"]
    fig,ax=plt.subplots(figsize=(10.5,5.5),layout="constrained")
    for i,arm in enumerate("ABC"):
        values=[]
        for category in categories:
            rr=[r for r in table if r["arm"]==arm and r["category"]==category]
            values.append(100*sum(r["correct"] for r in rr)/sum(r["required"] for r in rr))
        bars=ax.bar(np.arange(4)+(i-1)*.25,values,.23,color=colors[i],label={"A":"A  LLM only","B":"B  + tools","C":"C  + evidence review"}[arm])
        ax.bar_label(bars,fmt="%.0f",padding=3,fontsize=9)
    ax.set_xticks(range(4),["Lookup","Derived metrics","Multiple conclusions","Faulty data"])
    ax.set_ylim(0,119); ax.set_yticks([0,20,40,60,80,100]); ax.set_ylabel("Required answer slots correct (%)")
    ax.set_title("Controlled sample tasks: accuracy by question type",loc="left",pad=16)
    ax.legend(loc="upper center",bbox_to_anchor=(.5,-.12),ncol=3,frameon=False)
    fig.supxlabel("12 questions × 2 runs per arm · Failed trials retained · Structured grading, no human prose score",fontsize=9)
    for extension in ("png","svg","pdf"): fig.savefig(directory/f"accuracy.{extension}",bbox_inches="tight")
    plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(10.5,5),layout="constrained")
    for ax,key,title,label in [(axes[0],"median_seconds","Median end-to-end latency","Seconds per trial"),(axes[1],"mean_tools","Mean calculation calls","Calls per trial")]:
        bars=ax.bar(list("ABC"),[arms[a][key] for a in "ABC"],color=colors,width=.6)
        ax.bar_label(bars,fmt="%.1f",padding=4)
        ax.set_title(title,loc="left"); ax.set_ylabel(label); ax.set_ylim(0,max([arms[a][key] for a in "ABC"]+[1])*1.25)
    fig.suptitle("Cost of tools and bounded evidence review",x=.01,ha="left",fontsize=15)
    fig.supxlabel("A: LLM only  ·  B: + tools  ·  C: + review\nIncludes startup and failures; C is not compute-matched. Dollar cost unavailable.",fontsize=9)
    for extension in ("png","svg","pdf"): fig.savefig(directory/f"efficiency.{extension}",bbox_inches="tight")
    plt.close(fig)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("directory",type=Path)
    print(json.dumps(summarize(parser.parse_args().directory.resolve()),ensure_ascii=False,indent=2))
