"""Rerun a source batch's failed attempts once, preserving its original scores."""

import argparse
import concurrent.futures
import csv
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from onchain_agent.benchmark.build import SUITE, dump
from onchain_agent.benchmark.runner import digest, execute, lines, verify_seal
from onchain_agent.benchmark.scoring import grade


def select_failed(source, seal):
    if json.loads((source / "seal.json").read_text()) != seal:
        raise ValueError("Source batch does not match the frozen protocol")
    selected = []
    for item in seal["order"]:
        path = source / "trials" / item["id"] / "result.json"
        result = json.loads(path.read_text())
        if result.get("failure"):
            selected.append({**item, "original_failure": result["failure"],
                             "original_result_sha256": digest(path)})
    return selected


def check_originals(source, selected):
    for item in selected:
        path = source / "trials" / item["id"] / "result.json"
        if digest(path) != item["original_result_sha256"]:
            raise ValueError("Original result changed: " + item["id"])


def summarize(destination, selected):
    references = json.loads((SUITE / "reference.json").read_text())
    rows, responses = [], []
    for item in selected:
        trial = destination / "trials" / item["id"]
        result = json.loads((trial / "result.json").read_text())
        packet = json.loads((SUITE / "packets" / f'{item["case_id"]}.json').read_text())
        audits = lines(trial / "requests.jsonl")
        requests = [r for r in audits if r["type"] == "request"]
        allowed = [] if item["arm"] == "A" else ["mcp__benchmark__analyze"]
        isolation = bool(requests) and all(r["tools"] == allowed for r in requests)
        failure = result.get("failure") or (None if isolation else "missing_or_invalid_tool_audit")
        score = grade(result.get("final"), references[item["case_id"]], packet, failure)
        row = {"id": item["id"], "arm": item["arm"], "case_id": item["case_id"],
               "original_failure": item["original_failure"], "failure": failure or "",
               "correct": score["correct"], "required": score["required"],
               "task_pass": score["task_pass"], "status_correct": score["status_correct"],
               "isolation_pass": isolation, "seconds": result.get("elapsed_seconds"),
               "llm_requests": len(requests), "tool_calls": len(lines(trial / "tools.jsonl")),
               "total_tokens_reported": sum(r["usage"].get("totalTokens", 0) for r in audits if r["type"] == "usage")}
        rows.append(row)
        responses.append({"id": item["id"], "original_failure": item["original_failure"],
                          "failure": failure, "draft": result.get("draft"), "final": result.get("final"),
                          "grading": score, "independent_human_review": "pending"})
    if rows:
        with (destination / "trials.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    arms = {}
    for arm in "ABC":
        rr = [r for r in rows if r["arm"] == arm]
        times = [r["seconds"] for r in rr if r["seconds"] is not None]
        arms[arm] = {"attempted": len(rr), "successful": sum(not r["failure"] for r in rr),
                     "correct": sum(r["correct"] for r in rr), "required": sum(r["required"] for r in rr),
                     "task_pass": sum(r["task_pass"] for r in rr),
                     "median_seconds": statistics.median(times) if times else None}
    summary = {"kind": "user_requested_failed_only_retry", "attempted": len(rows),
               "successful": sum(not r["failure"] for r in rows),
               "failed": sum(bool(r["failure"]) for r in rows), "arms": arms,
               "all_tool_audits_pass": all(r["isolation_pass"] for r in rows),
               "interpretation": "Selected recovery attempts, not an independently sampled A/B/C comparison. Original scores and failures are retained."}
    dump(destination / "summary.json", summary)
    dump(destination / "responses.json", responses)
    text = ["# 第一批失败调用补跑", "",
            "按用户要求，对第一批有明确 failure 的记录各补跑一次。只选择调用失败，不重跑评分低但调用成功的答案。原失败记录与两批完整评测分数保持不变。", "",
            f'本次 {len(rows)} 次，成功 {summary["successful"]} 次，仍失败 {summary["failed"]} 次。', "",
            "| 组别 | 调用成功 / 尝试 | 严格字段正确 / 要求 | 完整任务通过 | 中位耗时 |",
            "| --- | --- | --- | --- | --- |"]
    for arm, value in arms.items():
        duration = f'{value["median_seconds"]:.2f} 秒' if value["median_seconds"] is not None else "无"
        text.append(f'| {arm} | {value["successful"]}/{value["attempted"]} | {value["correct"]}/{value["required"]} | {value["task_pass"]}/{value["attempted"]} | {duration} |')
    text += ["", "成功仅表示取得有效最终回答，不等于所有字段、状态或解释均正确。沿用冻结评分，正文仍待独立人工复核。", "",
             "三组补跑的题目构成与数量不同，不能用这个子集比较组间能力或替换原批次分数。这次记录用于核对网络恢复后的调用情况；没有按题取最好的一次。", "",
             "- [逐次结果](trials.csv)", "- [本次汇总](summary.json)",
             "- [回答与评分](responses.json)", "- [补跑清单与原始结果哈希](retry_manifest.json)"]
    (destination / "README.md").write_text("\n".join(text) + "\n")
    return summary


def run(source, destination, concurrency=2):
    source, destination = source.resolve(), destination.resolve()
    if source == destination or source in destination.parents or destination in source.parents:
        raise ValueError("Use a separate sibling output directory")
    seal = verify_seal()
    selected = select_failed(source, seal)
    destination.mkdir(parents=True, exist_ok=True)
    manifest_path = destination / "retry_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest["selected"] != selected or manifest["source_directory"] != str(source):
            raise ValueError("Existing retry plan differs from selected source failures")
    else:
        manifest = {"kind": "user_requested_failed_only_retry", "source_directory": str(source),
                    "created_at_utc": datetime.now(timezone.utc).isoformat(), "concurrency": concurrency,
                    "selection": "Every source result with a nonempty failure, in the original frozen order. One new attempt per selected ID.",
                    "selected": selected}
        dump(manifest_path, manifest)
        dump(destination / "seal.json", seal)
    protocol = json.loads((SUITE / "protocol.json").read_text())
    cases = {case["id"]: case for case in json.loads((SUITE / "cases.json").read_text())}
    check_originals(source, selected)
    print(json.dumps({"selected": len(selected), "output": str(destination)}), flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(execute, {"id": item["id"], "arm": item["arm"], "repeat": item["repeat"],
                    "case": cases[item["case_id"]], "packet_path": str(SUITE / "packets" / f'{item["case_id"]}.json'),
                    "directory": str(destination / "trials" / item["id"])}, protocol["trial_timeout_seconds"])
                   for item in selected]
        for done, future in enumerate(concurrent.futures.as_completed(futures), 1):
            result = future.result()
            print(json.dumps({"done": done, "total": len(selected), "id": result["id"],
                              "failure": result.get("failure"), "seconds": result.get("elapsed_seconds")}), flush=True)
    check_originals(source, selected)
    verify_seal()
    print(json.dumps(summarize(destination, selected), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--concurrency", type=int, choices=[1, 2], default=2)
    args = parser.parse_args()
    run(args.source, args.destination, args.concurrency)
