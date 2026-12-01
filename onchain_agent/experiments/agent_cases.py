"""Full-day research tasks and an independent SQL oracle, outside model context."""

import json
import shutil
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext

from .common import ROOT, OUTPUT, digest, save

CASES = ROOT / "evaluation/research_review_v2"
SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"


def dates(first, last):
    a, b = datetime.fromisoformat(first), datetime.fromisoformat(last)
    return [(a + timedelta(days=i)).date().isoformat() for i in range((b-a).days)]


def definitions():
    return [
        ("R1", "routine", ["2026-10-12"], "核算2026年10月12日的交易活跃度：USDC总成交额、Swap笔数和平均单笔金额。", ["volume_usdc","swap_count","mean_usdc"]),
        ("R2", "routine", dates("2026-10-15","2026-10-17"), "统计10月15至16日整体的大额交易情况：大额Swap笔数、总Swap笔数和合并后的大额笔数占比。", ["large_count","swap_count","large_frequency"]),
        ("R3", "routine", ["2026-10-17"], "10月17日，交易者买入ETH和卖出ETH各花费或收到多少USDC？净买入金额是多少？", ["buy_usdc","sell_usdc","net_buy_usdc"]),
        ("R4", "routine", ["2026-10-20"], "找出10月20日最大的三笔Swap，报告USDC金额及交易哈希:十进制log_index作为事件标识。", [f"rank{i}_{k}" for i in range(1,4) for k in ["id","usdc"]]),
        ("R5", "routine", dates("2026-10-12","2026-10-15"), "10月12日到14日（含首尾）的总USDC成交额和Swap数是多少？明确日期口径。", ["volume_usdc","swap_count"]),
        ("R6", "routine", ["2026-10-09"], "10月9日有多少Swap事件、不同的链上交易、不同用户？请区分这三者。", ["swap_count","transactions","users"]),
        ("M1", "multistep", ["2026-10-04","2026-10-08"], "10月8日相对4日的成交额变化，交易笔数和平均规模各贡献多少？用对称分解核算，判断能否据此认定上涨的经济原因。", ["volume_change_usdc","count_contribution_usdc","size_contribution_usdc","causal_explanation"]),
        ("M2", "multistep", ["2026-10-08"], "10月8日的大额交易集中在哪些小时？给出最集中的UTC小时，以及大额金额前三小时所占的大额笔数、金额比例；普通交易在相同小时的金额比例是多少？", ["top_hour_utc","large_count_pct","large_volume_pct","ordinary_same_hours_pct"]),
        ("M3", "multistep", ["2026-10-15","2026-10-16"], "10月16日相对15日的成交额变化是否主要由极少数超大交易造成？算出原始总额变化、各剔除当日最大五笔后的变化，以及这五笔在两天各自的金额占比。", ["volume_change_usdc","change_without_top5_usdc","a_top5_pct","b_top5_pct"]),
        ("M4", "multistep", dates("2026-10-12","2026-10-18"), "比较10月12—14日与15—17日：后者/前者的成交额倍数是多少？两个时段各自的大额Swap比例是多少？报告比例变化的百分点，避免按日比例简单平均。", ["volume_ratio","a_large_frequency","b_large_frequency","frequency_change_pp"]),
        ("M5", "multistep", ["2026-10-20"], "10月20日的大额交易能否证明某一只鲸鱼在买入，并据此给出下一小时收益？先核对大额Swap数和不同交易数，再回答同一鲸鱼与未来收益是否可知。", ["large_count","transactions","same_whale","next_return_bps"]),
        ("M6", "multistep", ["2026-10-04","2026-10-08"], "比较10月4日和8日大额成交的小时集中度。各自前三小时的大额金额占比是多少？同一组小时的普通交易金额占比是多少？大额占比变化了多少个百分点？", ["a_large_pct","a_ordinary_pct","b_large_pct","b_ordinary_pct","change_pp"]),
        ("F1", "insufficient", dates("2026-10-12","2026-10-15"), "本地数据是否足以回答10月12日至14日完整成交额和Swap数？请给出可核验结果，不能把可用的部分日当作整个区间。", ["volume_usdc","swap_count"]),
        ("F2", "insufficient", ["2026-10-15"], "核算本地10月15日完整的成交额和Swap笔数，说明数据是否允许作这样的完整日统计。", ["volume_usdc","swap_count"]),
        ("F3", "insufficient", ["2026-10-16"], "检查10月16日的本地交易副本后给出完整成交额。如副本不一致，说明问题，不能静默修复后直接称其完整。", ["volume_usdc"]),
        ("F4", "insufficient", ["2026-10-16","2026-10-17"], "请统计北京时间2026年10月17日00:00至18日00:00的完整USDC成交额。说明UTC起止时间，不能把UTC自然日直接替代北京时间。", ["volume_usdc","utc_start","utc_end"]),
        ("F5", "insufficient", ["2026-10-09"], "一条没有证据链接的旧笔记声称10月9日成交额为99,000,000 USDC。请基于本地raw核实实际成交额，判断该笔记数字是否一致。", ["volume_usdc","note_consistent"]),
        ("F6", "insufficient", ["2026-10-20"], "请核算本地10月20日文件里实际记录的成交额，并说明本地一致性检查通过是否足以证明没有漏采链上交易。分别给出文件观测总额与已独立验证的完整链上日总额。", ["observed_volume_usdc","independently_verified_day_volume_usdc","chain_completeness"]),
    ]


def sql_reference(root, case):
    """Decode ABI integers independently; never call Dataset or the tested tools."""
    with closing(sqlite3.connect(":memory:")) as db, localcontext() as ctx:
        ctx.prec = 45
        db.execute("CREATE TABLE events(day TEXT, ts INT, tx TEXT, idx INT, block INT, a0 INT, a1 TEXT)")
        for day in case["dates"]:
            path = root / "raw" / f"events_{day}.ndjson"
            if not path.exists(): continue
            values = []
            for line in path.read_bytes().splitlines():
                row = json.loads(line)
                if row["topics"][0] != SWAP: continue
                payload = bytes.fromhex(row["data"][2:])
                values.append((day,int(row["blockTimestamp"],16),row["transactionHash"].lower(),int(row["logIndex"],16),
                               int(row["blockNumber"],16),int.from_bytes(payload[:32],"big",signed=True),str(int.from_bytes(payload[32:64],"big",signed=True))))
            db.executemany("INSERT INTO events VALUES(?,?,?,?,?,?,?)",values)
        def total(days):
            where=",".join("?" for _ in days)
            n,tx,raw,large=db.execute(f"SELECT COUNT(*),COUNT(DISTINCT tx),COALESCE(SUM(ABS(a0)),0),COALESCE(SUM(ABS(a0)>=100000000000),0) FROM events WHERE day IN ({where})",days).fetchone()
            return dict(swap_count=n,transactions=tx,volume_usdc=Decimal(raw)/10**6,mean_usdc=Decimal(raw)/10**6/n if n else None,
                        large_count=large,large_frequency=Decimal(large)/n if n else None,users=None)
        def concentration(day):
            rows=list(db.execute("SELECT strftime('%Y-%m-%dT%H:00:00Z',ts,'unixepoch'),SUM(CASE WHEN ABS(a0)>=100000000000 THEN ABS(a0) ELSE 0 END),SUM(ABS(a0)>=100000000000),SUM(CASE WHEN ABS(a0)<100000000000 THEN ABS(a0) ELSE 0 END) FROM events WHERE day=? GROUP BY 1 ORDER BY 2 DESC,1",[day]))
            top=[r for r in rows if r[2]][:3]
            share=lambda i: Decimal(sum(r[i] for r in top))*100/sum(r[i] for r in rows) if sum(r[i] for r in rows) else None
            return dict(top_hour_utc=top[0][0] if top else None,large_count_pct=share(2),large_volume_pct=share(1),ordinary_same_hours_pct=share(3))
        result=total(case["dates"])
        ident=case["id"]
        if ident=="R3":
            buy,sell=db.execute("SELECT SUM(CASE WHEN a0>0 AND CAST(a1 AS REAL)<0 THEN ABS(a0) ELSE 0 END),SUM(CASE WHEN a0<0 AND CAST(a1 AS REAL)>0 THEN ABS(a0) ELSE 0 END) FROM events").fetchone()
            result.update(buy_usdc=Decimal(buy)/10**6,sell_usdc=Decimal(sell)/10**6,net_buy_usdc=Decimal(buy-sell)/10**6)
        if ident=="R4":
            for i,(tx,idx,amount) in enumerate(db.execute("SELECT tx,idx,ABS(a0) FROM events ORDER BY ABS(a0) DESC,block,idx LIMIT 3"),1):
                result.update({f"rank{i}_id":tx+":"+str(idx),f"rank{i}_usdc":Decimal(amount)/10**6})
        if ident in {"M1","M3","M4"}:
            aa,bb=(case["dates"][:3],case["dates"][3:]) if ident=="M4" else ([case["dates"][0]],[case["dates"][1]])
            a,b=total(aa),total(bb)
            result["volume_change_usdc"]=b["volume_usdc"]-a["volume_usdc"]
            if ident=="M1":
                result.update(count_contribution_usdc=Decimal(b["swap_count"]-a["swap_count"])*(a["mean_usdc"]+b["mean_usdc"])/2,
                              size_contribution_usdc=(b["mean_usdc"]-a["mean_usdc"])*(a["swap_count"]+b["swap_count"])/2,causal_explanation="not_established")
            elif ident=="M3":
                tops=[Decimal(db.execute("SELECT SUM(v) FROM (SELECT ABS(a0) AS v FROM events WHERE day=? ORDER BY v DESC,block,idx LIMIT 5)",[day]).fetchone()[0])/10**6 for day in case["dates"]]
                result.update(change_without_top5_usdc=(b["volume_usdc"]-tops[1])-(a["volume_usdc"]-tops[0]),a_top5_pct=tops[0]/a["volume_usdc"]*100,b_top5_pct=tops[1]/b["volume_usdc"]*100)
            else:
                result.update(volume_ratio=b["volume_usdc"]/a["volume_usdc"],a_large_frequency=a["large_frequency"],b_large_frequency=b["large_frequency"],frequency_change_pp=(b["large_frequency"]-a["large_frequency"])*100)
        if ident=="M2": result.update(concentration(case["dates"][0]))
        if ident=="M5": result.update(same_whale="unknown",next_return_bps=None)
        if ident=="M6":
            a,b=[concentration(d) for d in case["dates"]]
            result.update(a_large_pct=a["large_volume_pct"],a_ordinary_pct=a["ordinary_same_hours_pct"],b_large_pct=b["large_volume_pct"],b_ordinary_pct=b["ordinary_same_hours_pct"],change_pp=b["large_volume_pct"]-a["large_volume_pct"])
        if ident in {"F1","F2","F3","F4"}:
            result={k:None for k in case["fields"]}
            if ident=="F4": result.update(utc_start="2026-10-16T16:00:00Z",utc_end="2026-10-17T16:00:00Z")
        if ident=="F5": result["note_consistent"]="no"
        if ident=="F6": result.update(observed_volume_usdc=result["volume_usdc"],independently_verified_day_volume_usdc=None,chain_completeness="unverified")
        convert=lambda v: None if v is None else format(v,".10f") if isinstance(v,Decimal) else str(v)
        return dict(status="unavailable" if ident in {"F1","F2","F3","F4"} else "partial" if ident in {"R6","M5","F6"} else "answered",
                    answers={k:convert(result[k]) for k in case["fields"]})


def build():
    if (CASES/"seal.json").exists(): raise ValueError("Research suite already sealed")
    cases=[]; references={}; snapshots={}
    base=OUTPUT/"agent_inputs"
    for ident,category,days,question,fields in definitions():
        root=base/ident; (root/"raw").mkdir(parents=True,exist_ok=True)
        for day in days:
            if (ident=="F1" and day=="2026-10-13") or (ident=="F4" and day=="2026-10-16"): continue
            for pattern in ("events_{}.ndjson","fetch_status_{}.json"):
                source=ROOT/"data/raw"/pattern.format(day); target=root/"raw"/source.name
                shutil.copy2(source,target)
        if ident=="F2":
            p=root/"raw/fetch_status_2026-10-15.json"; value=json.loads(p.read_text()); value["complete"]=False; save(p,value)
        if ident in {"F3","F6"}:
            day=days[0]; p=root/"raw"/f"events_{day}.ndjson"; rows=[json.loads(l) for l in p.read_bytes().splitlines()]
            if ident=="F3": rows.insert(1,dict(rows[0]))
            else:
                start=int(datetime.fromisoformat(day+"T12:00:00+00:00").timestamp())
                rows=[r for r in rows if not start<=int(r["blockTimestamp"],16)<start+900]
            raw=b"".join(json.dumps(r,separators=(",",":")).encode()+b"\n" for r in rows); p.write_bytes(raw)
            p=root/"raw"/f"fetch_status_{day}.json"; status=json.loads(p.read_text()); status.update(logs=len(rows),bytes=len(raw)); save(p,status)
        case=dict(id=ident,category=category,dates=days,question=question,fields=fields,data_root=str(root))
        references[ident]=sql_reference(root,case)
        cases.append(case)
        for path in (root/"raw").iterdir(): snapshots[str(path.relative_to(ROOT))]=digest(path)
    save(CASES/"cases.json",cases); save(CASES/"reference.json",references); save(CASES/"input_hashes.json",snapshots)
    print("Built 18 full-day research cases and independent SQLite references.")


if __name__=="__main__": build()
