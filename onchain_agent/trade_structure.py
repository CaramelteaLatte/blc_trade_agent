"""Trade composition and arithmetic volume attribution with numerical evidence."""

from decimal import Decimal, localcontext

from .data_tools import DataError, Dataset, UNITS, parse_date
from .data_quality import local_quality
from .transaction_charts import analyze, percentage

STRUCTURE_UNITS = {**UNITS, "large_swap_count": "events", "unclassified_swap_count": "events"}


def numeric_facts(prefix, row, evidence_ids):
    facts = []
    for key, value in row.items():
        if key in {"date_utc", "hour_utc", "size_bin_usdc", "lower_inclusive_usdc", "upper_exclusive_usdc"}:
            continue
        unit = STRUCTURE_UNITS.get(key)
        if unit is None:
            unit = "percent" if key.endswith("percentage") else "USDC"
        facts.append({"id": f"{prefix}/{key}", "metric": key,
                      "value": str(value) if value is not None else None,
                      "unit": unit, "evidence_ids": evidence_ids})
    return facts


def get_trade_structure(start, end, top_k=3, data_dir=None):
    if type(top_k) is not int or not 1 <= top_k <= 6:
        raise DataError("top_k must be an integer from 1 to 6.")
    if not 0 < (parse_date(end) - parse_date(start)).days <= 31:
        raise DataError("Trade structure supports 1–31 UTC days per query.")
    data = analyze(start, end, data_dir)
    hours = data["hourly"]
    order = lambda row, key: (-Decimal(row[key]), row["date_utc"], row["hour_utc"])
    largest = sorted((h for h in hours if h["large_swap_count"]), key=lambda h: order(h, "large_usdc_volume"))[:top_k]
    busiest = sorted((h for h in hours if h["swap_count"]), key=lambda h: order(h, "usdc_volume"))[:top_k]
    large_sum = sum((Decimal(h["large_usdc_volume"]) for h in largest), Decimal(0))
    ordinary_same_hours = sum((Decimal(h["usdc_volume"]) - Decimal(h["large_usdc_volume"]) for h in largest), Decimal(0))
    ordinary_total = Decimal(data["totals"]["usdc_volume"]) - Decimal(data["concentration"]["large_usdc_volume"])
    concentration = {**data["concentration"],
        "top_hours_large_volume_percentage": percentage(large_sum, Decimal(data["concentration"]["large_usdc_volume"])),
        "top_hours_large_count_percentage": percentage(sum(h["large_swap_count"] for h in largest), data["concentration"]["large_swap_count"]),
        "same_hours_ordinary_volume_percentage": percentage(ordinary_same_hours, ordinary_total)}
    refs = data["source_refs"]
    ids = [ref["id"] for ref in refs]
    prefix = f"structure:{start}..{end}:top{top_k}"
    facts = []
    for name, row in [("totals", data["totals"]), ("concentration", concentration), ("direction", data["direction"])]:
        facts.extend(numeric_facts(prefix + "/" + name, row, ids))
    for i, row in enumerate(data["size_distribution"]):
        facts.extend(numeric_facts(f"{prefix}/size_bin/{i}", row, ids))
    for name, rows in [("top_large_hours", largest), ("top_volume_hours", busiest)]:
        for row in rows:
            hour = f"{row['date_utc']}T{row['hour_utc']:02}:00:00Z"
            facts.extend(numeric_facts(f"{prefix}/{name}/{hour}", row, [f"snapshot:{row['date_utc']}"]))
    return {"status": "ok", "data_mode": "local_raw", "pool": data["pool"],
            "period_utc": data["period_utc"], "data_quality": data["data_quality"],
            "totals": data["totals"], "concentration": concentration, "direction": data["direction"],
            "size_distribution": data["size_distribution"], "top_large_hours": largest,
            "top_volume_hours": busiest, "top_k": top_k, "facts": facts, "source_refs": refs,
            "definitions": {**data["definitions"],
                "top_large_hours": "Distinct UTC date-hour bins, ranked by large USDC volume descending; ties by UTC time. All qualifying swaps counted, not just the largest five swaps.",
                "same_hours_ordinary_volume_percentage": "Ordinary (<100000 USDC) volume in the selected large-trade hours / all ordinary volume *100. This is a descriptive comparator, not a significance test."},
            "limitations": data["limitations"]}


def volume_decomposition(a, b):
    """Symmetric count/size attribution; both interactions split equally."""
    with localcontext() as ctx:
        ctx.prec = 50
        na, nb = a["swap_count"], b["swap_count"]
        va, vb = Decimal(a["usdc_volume"]), Decimal(b["usdc_volume"])
        delta = vb - va
        count = size = residual = None
        if na and nb:
            ma, mb = va / na, vb / nb
            count = (Decimal(nb - na) * (ma + mb) / 2).quantize(Decimal("0.000001"))
            size = ((mb - ma) * Decimal(na + nb) / 2).quantize(Decimal("0.000001"))
            residual = delta - count - size
        return {"volume_change_usdc": format(delta, "f"),
                "count_contribution_usdc": format(count, "f") if count is not None else None,
                "mean_size_contribution_usdc": format(size, "f") if size is not None else None,
                "rounding_residual_usdc": format(residual, "f") if residual is not None else None}


def compare_volume_drivers(a_start, a_end, b_start, b_end, data_dir=None):
    a, b = [get_trade_structure(start, end, data_dir=data_dir)
            for start, end in [(a_start, a_end), (b_start, b_end)]]
    refs = list({ref["id"]: ref for ref in a["source_refs"] + b["source_refs"]}.values())
    Dataset(data_dir)._evidence(sorted(ref["date_utc"] for ref in refs))
    ids = [ref["id"] for ref in refs]
    prefix = f"drivers:{a_start}..{a_end}:{b_start}..{b_end}"
    effects = volume_decomposition(a["totals"], b["totals"])
    changes = [{"size_bin_usdc": ra["size_bin_usdc"],
                "volume_change_usdc": format(Decimal(rb["usdc_volume"]) - Decimal(ra["usdc_volume"]), "f")}
               for ra, rb in zip(a["size_distribution"], b["size_distribution"])]
    facts = numeric_facts(prefix, effects, ids)
    for name, result in [("a", a), ("b", b)]:
        facts.extend(numeric_facts(prefix + "/" + name, result["totals"], ids))
    for i, row in enumerate(changes):
        facts.extend(numeric_facts(f"{prefix}/size_bin/{i}", row, ids))
    return {"status": "ok", "data_mode": "local_raw", "pool": a["pool"],
            "period_a": a["period_utc"], "period_b": b["period_utc"],
            "metrics_a": a["totals"], "metrics_b": b["totals"],
            "decomposition": effects, "size_bin_contributions": changes,
            "facts": facts, "source_refs": refs,
            "data_quality": local_quality([a["period_utc"], b["period_utc"]], refs),
            "definitions": {"count_contribution_usdc": "(Nb-Na)*(Ma+Mb)/2, with M=V/N.",
                "mean_size_contribution_usdc": "(Mb-Ma)*(Na+Nb)/2. Contributions rounded to 6 USDC decimals; plus rounding residual equal Vb-Va; null if either period has zero swaps.",
                "size_bin_contributions": "B minus A USDC volume in each fixed disjoint trade-size bin; sums to total volume change."},
            "limitations": a["limitations"] + ["Arithmetic attribution, not a causal explanation; unequal durations compare totals, not activity rates."]}
