"""Independent SQLite aggregation oracle. Does not import benchmark tools/Dataset."""

import sqlite3
from decimal import Decimal, localcontext


def reference(packet, case):
    groups = case["groups"]
    with sqlite3.connect(":memory:") as db, localcontext() as ctx:
        ctx.prec = 45
        db.execute("CREATE TABLE swaps(id TEXT, grp TEXT, ts TEXT, tx TEXT, block INTEGER, idx INTEGER, a0 INTEGER, a1 TEXT)")
        db.executemany("INSERT INTO swaps VALUES(?,?,?,?,?,?,?,?)", [(r["id"], r["group"], r["timestamp_utc"], r["transaction_hash"],
                        r["block_number"], r["log_index"], int(r["amount0_raw"]), r["amount1_raw"]) for r in packet["rows"]])
        slots = ",".join("?" for _ in groups)
        scope = f"grp IN ({slots})"
        missing = any(g not in packet["groups"] for g in groups)
        incomplete = any(not packet["groups"][g]["collection_complete"] for g in groups if g in packet["groups"])
        dup = db.execute(f"SELECT 1 FROM swaps WHERE {scope} GROUP BY tx,idx HAVING COUNT(*)>1 LIMIT 1", groups).fetchone()
        reason = "missing_group" if missing else "incomplete_collection" if incomplete else "duplicate_log" if dup else None
        if reason:
            return {"status": "unavailable", "answers": {key: None for key in case["fields"]}, "required_codes": [reason]}
        n, txs, amount, large = db.execute(f"SELECT COUNT(*),COUNT(DISTINCT tx),SUM(ABS(a0)),SUM(ABS(a0)>=100000000000) FROM swaps WHERE {scope}", groups).fetchone()
        volume = Decimal(amount)/1000000
        values = {"swap_count": n, "unique_transactions": txs, "unique_users": None, "volume_usdc": volume,
                  "mean_usdc": volume/n, "large_count": large, "large_frequency": Decimal(large)/n}
        for label, condition in [("buy", "a0>0 AND CAST(a1 AS REAL)<0"), ("sell", "a0<0 AND CAST(a1 AS REAL)>0")]:
            raw = db.execute(f"SELECT COALESCE(SUM(ABS(a0)),0) FROM swaps WHERE {scope} AND {condition}", groups).fetchone()[0]
            values[label + "_usdc"] = Decimal(raw)/1000000
        values["net_buy_usdc"] = values["buy_usdc"] - values["sell_usdc"]
        if case["operation"] == "lookup":
            raw = db.execute("SELECT ABS(a0) FROM swaps WHERE id=?", [case["row_id"]]).fetchone()[0]
            values["row_volume_usdc"] = Decimal(raw)/1000000
        if case["operation"] == "largest":
            for i,(identifier,raw) in enumerate(db.execute(f"SELECT id,ABS(a0) FROM swaps WHERE {scope} ORDER BY ABS(a0) DESC,block,idx LIMIT 3",groups),1):
                values[f"rank{i}_row_id"], values[f"rank{i}_usdc"] = identifier, Decimal(raw)/1000000
        if case["operation"] == "attribution":
            agg = {g: db.execute("SELECT COUNT(*),SUM(ABS(a0)) FROM swaps WHERE grp=?", [g]).fetchone() for g in groups}
            na, va = agg[groups[0]]
            nb, vb = agg[groups[1]]
            # Independent algebra using raw integer sums, not the tool's mean helper.
            count_part = Decimal(nb-na)*(Decimal(va)/na+Decimal(vb)/nb)/2000000
            size_part = (Decimal(vb)/nb-Decimal(va)/na)*Decimal(na+nb)/2000000
            values.update(volume_change_usdc=Decimal(vb-va)/1000000,
                          count_contribution_usdc=count_part, mean_contribution_usdc=size_part)
        if case["operation"] == "hours":
            hours = list(db.execute(f"SELECT SUBSTR(ts,1,13), SUM(CASE WHEN ABS(a0)>=100000000000 THEN ABS(a0) ELSE 0 END), SUM(ABS(a0)>=100000000000), SUM(CASE WHEN ABS(a0)<100000000000 THEN ABS(a0) ELSE 0 END) FROM swaps WHERE {scope} GROUP BY SUBSTR(ts,1,13) ORDER BY 2 DESC,1", groups))
            top = [h for h in hours if h[2]][:3]
            denom = sum(h[3] for h in hours)
            values.update(top_hour_utc=top[0][0] if top else None,
                          large_count_share_top3=Decimal(sum(h[2] for h in top))/large if large else None,
                          large_volume_share_top3=Decimal(sum(h[1] for h in top))/sum(h[1] for h in hours) if large else None,
                          ordinary_volume_share_same3=Decimal(sum(h[3] for h in top))/denom if denom else None)
        values["next_hour_return_bps"] = None
        convert = lambda v: None if v is None else format(v, ".12f") if isinstance(v, Decimal) else str(v)
        return {"status": "partial" if case["id"] in {"L2", "M3"} else "answered",
                "answers": {k: convert(values[k]) for k in case["fields"]},
                "required_codes": case["required_codes"] + ["sample_only", "independent_chain_not_verified"]}
