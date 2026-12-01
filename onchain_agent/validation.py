"""Check structured report claims against the current run's tool observations."""

import json


def parse_report(text: str) -> dict:
    clean = text.strip()
    if clean.startswith("```json\n") and clean.endswith("```"):
        clean = clean[8:-3].strip()
    report = json.loads(clean)
    if not isinstance(report, dict):
        raise ValueError("Expected a JSON report object.")
    if not isinstance(report.get("answer_markdown"), str) or not report["answer_markdown"].strip():
        raise ValueError("Report has no readable answer.")
    if not isinstance(report.get("claims"), list):
        raise ValueError("Report claims must be a list.")
    limitations = report.get("limitations")
    if not isinstance(limitations, list) or not limitations or not all(isinstance(x, str) and x.strip() for x in limitations):
        raise ValueError("Report must state concrete limitations.")
    return report


def validate_report(report: dict, observations: list[dict]) -> dict:
    facts, refs, errors = {}, {}, []
    fact_tools = set()
    unavailable_forecast = any(
        item["tool"] in {"get_live_eth_forecast", "get_eth_forecast"}
        and item["result"].get("status") in {"unavailable", "waiting_for_boundary"}
        and item["result"].get("forecast_complete") is False
        for item in observations
    )
    dataset_tools = {"get_live_eth_forecast", "get_online_forecast_status", "get_eth_forecast", "get_forecast_study", "get_data_quality", "get_trade_structure", "compare_volume_drivers", "get_daily_metrics", "get_period_metrics", "compare_periods", "get_large_trades", "get_live_metrics", "get_live_day_metrics", "get_volatility_study", "get_research_questions"}
    if not any(item["tool"] in dataset_tools for item in observations):
        errors.append("No dataset tool was called in this run.")
    for item in observations:
        result = item["result"]
        if result.get("status") != "ok":
            continue
        if result.get("data_mode") == "on_demand_rpc" and result.get("collection_complete") is not True:
            errors.append("Live metrics came from an incomplete collection.")
            continue
        if result.get("data_mode") == "historical_research" and result.get("study_complete") is not True:
            errors.append("Research facts came from an incomplete study.")
            continue
        if result.get("data_mode") in {"forecast_evaluation", "online_evaluation"} and result.get("study_complete") is not True:
            errors.append("Forecast evaluation is incomplete.")
            continue
        if result.get("data_mode") in {"historical_forecast", "prospective_forecast"} and result.get("forecast_complete") is not True:
            errors.append("Forecast inputs or model validation are incomplete.")
            continue
        for fact in result.get("facts", []):
            fact_tools.add(item["tool"])
            if fact["id"] in facts and fact != facts[fact["id"]]:
                errors.append(f"Conflicting tool fact: {fact['id']}")
            facts[fact["id"]] = fact
        for ref in result.get("source_refs", []):
            if ref["id"] in refs and refs[ref["id"]] != ref:
                errors.append(f"Conflicting evidence: {ref['id']}")
            refs[ref["id"]] = ref
    # Saved publication/scoring counts are diagnostics, not a new prediction.
    # A failed/waiting forecast may be explained without quoting those counts.
    status_only = unavailable_forecast and fact_tools == {"get_online_forecast_status"}
    if facts and not report["claims"] and not status_only:
        errors.append("Data was retrieved, but the report has no structured numerical claims.")
    used = set()
    for claim in report["claims"]:
        if not isinstance(claim, dict) or not isinstance(claim.get("fact_id"), str):
            errors.append("Malformed claim.")
            continue
        key = claim["fact_id"]
        if key in used:
            errors.append(f"Duplicate claim: {key}")
        used.add(key)
        fact = facts.get(key)
        if fact is None:
            errors.append(f"Unknown fact: {key}")
            continue
        if claim.get("value") != fact["value"] or claim.get("unit") != fact["unit"]:
            errors.append(f"Value or unit does not match: {key}")
        ids = claim.get("evidence_ids")
        if not isinstance(ids, list) or not all(isinstance(x, str) for x in ids):
            errors.append(f"Invalid evidence list: {key}")
        elif set(ids) != set(fact["evidence_ids"]) or any(x not in refs for x in ids):
            errors.append(f"Evidence does not fully support fact: {key}")
    return {"passed": not errors, "checked_claim_count": len(report["claims"]), "errors": errors,
            "scope": "Structured values, units and evidence only. Prose coverage, interpretations and causal claims require human review.",
            "source_refs": list(refs.values())}
