"""Share complete batches and clearly labelled post-run diagnostics, without sessions/secrets."""

import argparse
import csv
import hashlib
import json
import random
import shutil
import statistics
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from onchain_agent.benchmark.build import SUITE, dump
from onchain_agent.benchmark.runner import verify_seal
from onchain_agent.benchmark.scoring import grade


def export(sources, destination):
    seal=verify_seal()
    cases={c["id"]:c for c in json.loads((SUITE/"cases.json").read_text())}
    references=json.loads((SUITE/"reference.json").read_text())
    destination.mkdir(parents=True,exist_ok=True)
    diagnostics=[]; review_cards=[]; mapping=[]
    report=["# All controlled evaluation batches", "", "Both batches are retained; no per-question best-of selection. Strict scores below are the frozen scores, including failures. Successful-only timing and eligible draft comparisons are post-run diagnostics, not replacement primary outcomes.","",
            "| Batch | Arm | Success / attempts | Correct / required slots | Full tasks passed | Median seconds, all | Median seconds, successful only |",
            "|---|---|---:|---:|---:|---:|---:|"]
    for batch,source in enumerate(sources,1):
        if json.loads((source/"seal.json").read_text())!=seal: raise ValueError("Mismatched seal")
        summary=json.loads((source/"summary.json").read_text())
        out=destination/f"batch-{batch}"; out.mkdir(exist_ok=True)
        for name in ["summary.json","trials.csv","qualitative_review.json","README.md","seal.json",
                     "accuracy.png","accuracy.svg","accuracy.pdf","efficiency.png","efficiency.svg","efficiency.pdf"]:
            shutil.copy2(source/name,out/name)
        for arm in "ABC":
            s=summary["arms"][arm]
            records=[json.loads((source/"trials"/item["id"]/"result.json").read_text()) for item in seal["order"] if item["arm"]==arm]
            success=[r for r in records if not r.get("failure") and r.get("final")]
            median=statistics.median(r["elapsed_seconds"] for r in success) if success else None
            report.append(f'| {batch} | {arm} | {len(success)}/{len(records)} | {s["correct"]}/{s["required"]} | {s["task_pass"]}/{s["trials"]} | {s["median_seconds"]:.2f} | '+(f'{median:.2f}' if median is not None else "N/A")+" |")
            detail=dict(batch=batch,arm=arm,successful=len(success),attempts=len(records),successful_only_median_seconds=median,
                        strict_field_mismatches=[],status_mismatches=[],draft_pairs_eligible=0,draft_improved=0,draft_unchanged=0,draft_worsened=0,
                        draft_full_task_improved=0,draft_full_task_worsened=0)
            for r in records:
                packet=json.loads((SUITE/"packets"/f'{r["case_id"]}.json').read_text())
                final=grade(r.get("final"),references[r["case_id"]],packet,r.get("failure"))
                if not r.get("failure") and r.get("final"):
                    for field,ok in final["fields"].items():
                        if not ok: detail["strict_field_mismatches"].append(dict(id=r["id"],field=field,
                            actual=r["final"].get("answers",{}).get(field),expected=references[r["case_id"]]["answers"][field]))
                    if not final["status_correct"]: detail["status_mismatches"].append(dict(id=r["id"],actual=r["final"].get("status"),expected=references[r["case_id"]]["status"]))
                if arm=="C" and not r.get("failure") and r.get("draft") and r.get("final"):
                    before=grade(r["draft"],references[r["case_id"]],packet)
                    detail["draft_pairs_eligible"]+=1
                    delta=final["correct"]-before["correct"]
                    detail["draft_improved" if delta>0 else "draft_worsened" if delta<0 else "draft_unchanged"]+=1
                    detail["draft_full_task_improved"]+=int(final["task_pass"] and not before["task_pass"])
                    detail["draft_full_task_worsened"]+=int(before["task_pass"] and not final["task_pass"])
                review_cards.append(dict(source_key=f'{batch}:{r["id"]}',question=cases[r["case_id"]]["question"],case_id=r["case_id"],
                    reference=references[r["case_id"]],final=r.get("final"),failure=r.get("failure"),reviewer=None,
                    status="pending",unsupported_prose_claims=None,missing_requested_content=None,review_notes=""))
            diagnostics.append(detail)
        failures=sum(s["failed"] for s in summary["arms"].values())
        path=out/"README.md"
        text=path.read_text()
        text=text.replace("# Controlled agent comparison",f"# Batch {batch} — controlled agent comparison",1)
        text=text.replace("> 12 designed sample tasks",f"> **{failures}/72 attempts failed.** Consult [all batches and diagnostics](../README.md) and [scoring caveats](../../review_notes.md) before interpreting comparisons.\n\n> 12 designed sample tasks",1)
        text += "\nThe raw C draft-to-final aggregate includes zero-versus-zero failed records. Use eligible, successful draft pairs in [diagnostics](../diagnostics.json) when interpreting review effects.\n"
        path.write_text(text)
    dump(destination/"diagnostics.json",diagnostics)
    random.Random(20261126).shuffle(review_cards)
    for i,card in enumerate(review_cards,1):
        ident=f"R{i:03}"
        mapping.append(dict(review_id=ident,source_key=card.pop("source_key")))
        card["review_id"]=ident
    dump(destination/"review_cards.json",review_cards)
    dump(destination/"review_mapping.json",mapping)
    report += ["", "## How to interpret these results", "",
        "- Transport errors count as zero under the frozen protocol. A network-disrupted batch cannot establish which arm reasons better.",
        "- Exact hour strings and status labels can cause strict grading differences without an incorrect market statistic. All successful-trial mismatches are retained in [diagnostics.json](diagnostics.json); see [review notes](../review_notes.md).",
        "- The frozen raw C draft aggregate counts failed zero-versus-zero records as unchanged. The diagnostic file reports only pairs with a successful final answer and an available draft; unavailable pairs are not evidence that review had no effect.",
        "- Successful-only latency conditions on successful completion and is descriptive; it does not replace the all-attempt metric or repair network selection bias.",
        "- [Review cards](review_cards.json) hide explicit arm/batch labels. Wording can still reveal tool use. Keep [the mapping](review_mapping.json) separate from reviewers. No independent human reviews have yet been filled in.","",
        "## Batch figures and records",""]
    for i in range(1,len(sources)+1):
        report += [f"- [Batch {i}: full report](batch-{i}/README.md) · [CSV](batch-{i}/trials.csv) · [accuracy PNG](batch-{i}/accuracy.png) · [efficiency PNG](batch-{i}/efficiency.png)"]
    (destination/"README.md").write_text("\n".join(report)+"\n")
    dump(destination/"export_manifest.json",dict(kind="shareable outputs, not a blockchain attestation",files={str(p.relative_to(destination)):hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(destination.rglob("*")) if p.is_file() and p.name!="export_manifest.json"}))
    return diagnostics


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources",nargs="+",type=Path)
    parser.add_argument("--destination",type=Path,default=ROOT/"docs/agent_comparison/results")
    args=parser.parse_args(); export([p.resolve() for p in args.sources],args.destination.resolve())
