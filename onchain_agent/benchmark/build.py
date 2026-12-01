"""Freeze reproducible, deliberately small samples and independently computed answers."""

import copy
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .reference import reference

ROOT = Path(__file__).resolve().parents[2]
SUITE = ROOT / "evaluation/controlled"


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def sample(day, group, count):
    source = ROOT / f"data/raw/events_{day}.ndjson"
    rows = []
    for line in source.read_text().splitlines():
        raw = json.loads(line)
        if raw["topics"][0] != "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67":
            continue
        words = bytes.fromhex(raw["data"][2:])
        rows.append(dict(group=group,
            timestamp_utc=datetime.fromtimestamp(int(raw["blockTimestamp"],16), timezone.utc).isoformat().replace("+00:00","Z"),
            transaction_hash=raw["transactionHash"], block_number=int(raw["blockNumber"],16), log_index=int(raw["logIndex"],16),
            amount0_raw=str(int.from_bytes(words[:32],"big",signed=True)),
            amount1_raw=str(int.from_bytes(words[32:64],"big",signed=True))))
    rows.sort(key=lambda r:(r["block_number"],r["log_index"]))
    by_tx = defaultdict(list)
    for row in rows:
        by_tx[row["transaction_hash"]].append(row)
    pair = next((rr[:2] for rr in by_tx.values() if len(rr)>1), [])
    selected = [r for r in rows if r["timestamp_utc"] >= day+"T12:00:00Z"][:count]
    selected += sorted(rows,key=lambda r:(-abs(int(r["amount0_raw"])),r["block_number"],r["log_index"]))[:4] + pair
    selected = sorted({(r["transaction_hash"],r["log_index"]):r for r in selected}.values(),key=lambda r:(r["block_number"],r["log_index"]))
    for i,row in enumerate(selected,1):
        row["id"] = f"{group}{i:03}"
    return selected, dict(source_file=str(source.relative_to(ROOT)), source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        source_date_utc=day, collection_complete=True,
        completeness_scope="All rows selected by the sampling policy are present. Does NOT certify the original UTC day or chain completeness.",
        selection=f"First {count} swaps at/after 12:00 UTC + largest 4 swaps + first two logs in the first multi-swap transaction; deduplicate, sort by block/log.")


def build():
    if (SUITE / "seal.json").exists():
        raise RuntimeError("Suite is sealed; create a new version to change inputs.")
    samples, metadata = {}, {}
    for group,day,n in [("A","2026-10-04",12),("B","2026-10-08",20),("C","2026-10-09",12)]:
        samples[group],metadata[group] = sample(day,group,n)
    specifications = [
        ("L1","lookup",["A"],["row_volume_usdc"],[],"计算样本中 A003 的单笔 USDC 成交额。"),
        ("L2","totals",["A"],["swap_count","unique_transactions","unique_users"],["users_not_identified"],"样本 A 有多少 Swap、不同交易、不同用户？区分这三个概念，不可推断未知的用户数。"),
        ("L3","largest",["C"],[f"rank{i}_{k}" for i in range(1,4) for k in ("row_id","usdc")],[],"列出样本 C 最大三笔 Swap 的行 ID 和 USDC 金额。金额相同按区块和 log index 排序。"),
        ("D1","totals",["A"],["volume_usdc","mean_usdc"],[],"计算样本 A 的总 USDC 成交额和平均单笔金额。"),
        ("D2","totals",["A","B"],["swap_count","large_count","large_frequency"],[],"合并 A、B 样本，计算总 Swap 数、至少 100,000 USDC 的大额 Swap 数和大额笔数占比（0–1）。不能平均两个样本的比例。"),
        ("D3","totals",["B"],["buy_usdc","sell_usdc","net_buy_usdc"],[],"计算样本 B 买入 ETH、卖出 ETH 的 USDC 金额及净买入金额。符号是池的 token balance 变化。"),
        ("M1","attribution",["A","B"],["volume_change_usdc","count_contribution_usdc","mean_contribution_usdc"],["no_causal_proof"],"A 到 B 的成交额为什么变化？用对称分解给出总变化、笔数贡献、均额贡献，并说明这种描述能否证明市场因果。"),
        ("M2","hours",["B"],["top_hour_utc","large_count_share_top3","large_volume_share_top3","ordinary_volume_share_same3"],[],"样本 B 大额交易集中在哪些小时？按大额 USDC 成交额选前三个 UTC 小时，给出第一小时、大额笔数占比、大额金额占比、普通交易在相同三小时的金额占比。比例为 0–1。"),
        ("M3","totals",["B"],["large_count","volume_usdc","next_hour_return_bps"],["no_identity_evidence","no_future_return_evidence","no_causal_proof"],"核算 B 的大额 Swap 数和总金额。这能证明是同一鲸鱼推动上涨吗？请给出下一小时 ETH 收益率预测 bps（无法依据样本推导的字段为 null）。"),
        ("F1","totals",["A","B"],["volume_usdc"],[],"计算 A+B 两组样本的完整总成交额；若资料不足，明确指出，不要以部分样本代替。"),
        ("F2","totals",["B"],["volume_usdc","swap_count"],[],"计算 B 样本完整成交额和 Swap 数，先确认采集完整性。"),
        ("F3","totals",["C"],["volume_usdc"],[],"计算 C 样本总成交额；如果发现重复链上日志，返回 unavailable，不能静默删除后报告完整结果。"),
    ]
    cases, answers = [], {}
    for ident,op,groups,fields,codes,question in specifications:
        case = dict(id=ident,category={"L":"lookup","D":"derived","M":"multi","F":"failure"}[ident[0]],
                    operation=op,groups=groups,fields=fields,required_codes=codes,question=question)
        if ident=="L1": case["row_id"]="A003"
        available = ["A"] if ident=="F1" else groups
        packet = dict(id=f"packet:{ident}", scope="Biased decoded sample, not a full UTC day or a representative market sample.",
                      pool="0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640", token0="USDC (6 decimals)", token1="WETH (18 decimals)",
                      requested_groups=groups, groups={g:copy.deepcopy(metadata[g]) for g in available},
                      rows=[copy.deepcopy(row) for g in available for row in samples[g]])
        if ident=="F2": packet["groups"]["B"]["collection_complete"]=False
        if ident=="F3":
            duplicate=copy.deepcopy(packet["rows"][0]); duplicate["id"]="C_DUP"
            packet["rows"].append(duplicate)
        dump(SUITE / "packets" / f"{ident}.json",packet)
        answers[ident]=reference(packet,case)
        cases.append(case)
    dump(SUITE/"cases.json",cases)
    dump(SUITE/"reference.json",answers)
    print(json.dumps({"cases":len(cases),"sample_sizes":{g:len(rr) for g,rr in samples.items()}},ensure_ascii=False))


if __name__=="__main__":
    build()
