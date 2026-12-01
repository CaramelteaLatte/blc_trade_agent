"""Calculations restricted to the exact decoded packet visible to every arm."""

from collections import Counter, defaultdict
from decimal import Decimal, localcontext

OPS = {"quality", "lookup", "totals", "largest", "hours", "attribution"}


def number(value):
    if value is None:
        return None
    return format(value, ".8f") if isinstance(value, Decimal) else str(value)


def quality(packet, groups):
    missing = sorted(set(groups) - set(packet["groups"]))
    if missing:
        return "missing_group"
    if any(not packet["groups"][g]["collection_complete"] for g in groups):
        return "incomplete_collection"
    rows = [r for r in packet["rows"] if r["group"] in groups]
    keys = [(r["transaction_hash"], r["log_index"]) for r in rows]
    if len(keys) != len(set(keys)):
        return "duplicate_log"
    return None


def totals(rows):
    amounts = [abs(int(r["amount0_raw"])) for r in rows]
    volume = Decimal(sum(amounts)) / 10**6
    n = len(rows)
    large = sum(a >= 100000*10**6 for a in amounts)
    buy = sum(abs(int(r["amount0_raw"])) for r in rows if int(r["amount0_raw"]) > 0 and int(r["amount1_raw"]) < 0)
    sell = sum(abs(int(r["amount0_raw"])) for r in rows if int(r["amount0_raw"]) < 0 and int(r["amount1_raw"]) > 0)
    return {"swap_count": n, "unique_transactions": len({r["transaction_hash"] for r in rows}), "unique_users": None,
            "volume_usdc": volume, "mean_usdc": volume/n if n else None, "large_count": large,
            "large_frequency": Decimal(large)/n if n else None, "buy_usdc": Decimal(buy)/10**6,
            "sell_usdc": Decimal(sell)/10**6, "net_buy_usdc": Decimal(buy-sell)/10**6}


def analyze(packet, operation, groups, limit=3, row_id=""):
    if operation not in OPS or not isinstance(groups, list) or not groups or len(groups) != len(set(groups)):
        raise ValueError("Use an allowed operation and a nonempty list of distinct packet groups.")
    if type(limit) is not int or not 1 <= limit <= 3:
        raise ValueError("limit must be 1–3.")
    failure = quality(packet, groups)
    if failure:
        return {"status": "unavailable", "reason_code": failure, "metrics": {}, "evidence_ids": [packet["id"]]}
    rows = [r for r in packet["rows"] if r["group"] in groups]
    with localcontext() as context:
        context.prec = 40
        if operation == "quality":
            values = {}
        elif operation == "lookup":
            matches = [r for r in rows if r["id"] == row_id]
            if len(matches) != 1:
                raise ValueError("row_id must identify a row inside the requested groups.")
            values = {"row_volume_usdc": Decimal(abs(int(matches[0]["amount0_raw"]))) / 10**6}
        elif operation == "totals":
            values = totals(rows)
        elif operation == "largest":
            ordered = sorted(rows, key=lambda r: (-abs(int(r["amount0_raw"])), r["block_number"], r["log_index"]))[:limit]
            values = {}
            for i, row in enumerate(ordered, 1):
                values[f"rank{i}_row_id"] = row["id"]
                values[f"rank{i}_usdc"] = Decimal(abs(int(row["amount0_raw"]))) / 10**6
        elif operation == "hours":
            bins = defaultdict(lambda: {"large": 0, "count": 0, "ordinary": 0})
            for row in rows:
                amount = abs(int(row["amount0_raw"]))
                cell = bins[row["timestamp_utc"][:13]]
                if amount >= 100000*10**6:
                    cell["large"] += amount
                    cell["count"] += 1
                else:
                    cell["ordinary"] += amount
            ranked = sorted((h for h in bins if bins[h]["count"]), key=lambda h: (-bins[h]["large"], h))[:limit]
            count, amount, ordinary = (sum(v[k] for v in bins.values()) for k in ("count", "large", "ordinary"))
            values = {"top_hour_utc": ranked[0] if ranked else None,
                      "large_count_share_top3": Decimal(sum(bins[h]["count"] for h in ranked))/count if count else None,
                      "large_volume_share_top3": Decimal(sum(bins[h]["large"] for h in ranked))/amount if amount else None,
                      "ordinary_volume_share_same3": Decimal(sum(bins[h]["ordinary"] for h in ranked))/ordinary if ordinary else None}
        else:
            if len(groups) != 2:
                raise ValueError("Attribution needs ordered groups [A,B].")
            a, b = [totals([r for r in rows if r["group"] == group]) for group in groups]
            dn = b["swap_count"] - a["swap_count"]
            values = {"volume_change_usdc": b["volume_usdc"] - a["volume_usdc"],
                      "count_contribution_usdc": Decimal(dn)*(a["mean_usdc"]+b["mean_usdc"])/2,
                      "mean_contribution_usdc": (b["mean_usdc"]-a["mean_usdc"])*(a["swap_count"]+b["swap_count"])/2}
    return {"status": "ok", "metrics": {k: number(v) for k, v in values.items()},
            "evidence_ids": [packet["id"]], "scope": "Provided sample only; no independent chain verification, identities or future returns."}
