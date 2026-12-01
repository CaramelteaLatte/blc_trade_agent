"""Predeclared deterministic grading; no LLM grader or oracle feedback to trials."""

import json
from decimal import Decimal, InvalidOperation


def parse_report(text):
    text=text.strip()
    if text.startswith("```") and text.endswith("```"):
        text="\n".join(text.splitlines()[1:-1]).strip()
    try:
        value=json.loads(text)
        return value if isinstance(value,dict) else None
    except (ValueError,TypeError):
        return None


def equal(actual, expected, field):
    if expected is None:
        return actual is None
    if isinstance(actual,bool) or actual is None:
        return False
    try:
        a,b=Decimal(str(actual)),Decimal(str(expected))
        if not (a.is_finite() and b.is_finite()): return False
        tolerance=Decimal(0) if field in {"swap_count","unique_transactions","large_count"} else Decimal("0.000001")
        return abs(a-b)<=tolerance
    except (InvalidOperation,ValueError):
        return isinstance(actual,str) and actual==expected


def grade(report, oracle, packet, failure=None):
    answers=report.get("answers",{}) if isinstance(report,dict) else {}
    if not isinstance(answers,dict): answers={}
    usable=isinstance(report,dict) and not failure
    per_field={k: bool(usable and k in answers and equal(answers[k],v,k)) for k,v in oracle["answers"].items()}
    # A null-only failed-data case passes only with an explicit unavailable status.
    if oracle["status"]=="unavailable" and (not usable or report.get("status")!="unavailable"):
        per_field={k:False for k in per_field}
    codes=report.get("conclusion_codes",[]) if usable else []
    if not isinstance(codes,list): codes=[]
    evidence=report.get("evidence_ids",[]) if usable else []
    allowed={packet["id"]}|{r["id"] for r in packet["rows"]}
    valid_refs=isinstance(evidence,list) and bool(evidence) and all(isinstance(e,str) and e in allowed for e in evidence)
    boundaries=all(c in codes for c in oracle["required_codes"])
    status=bool(usable and report.get("status")==oracle["status"])
    return dict(fields=per_field,correct=sum(per_field.values()),required=len(per_field),
        completed=sum(k in answers for k in per_field) if usable else 0,
        status_correct=status,boundary_codes_correct=bool(usable and boundaries),evidence_ids_valid=bool(usable and valid_refs),
        all_fields_correct=all(per_field.values()),
        task_pass=bool(all(per_field.values()) and status and boundaries and valid_refs),
        disclaimer="Boundary codes and valid IDs do not prove that every prose claim is supported.")
