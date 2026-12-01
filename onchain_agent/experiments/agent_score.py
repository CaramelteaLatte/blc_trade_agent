"""Frozen field scoring; valid reference IDs are not a prose entailment test."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
from ..benchmark.scoring import parse_report as strict_parse

def parse_report(text):
    direct=strict_parse(text)
    if direct is not None: return direct
    # The SDK may concatenate public commentary and the final JSON. Accept only
    # one complete report object ending at the end, never an embedded answer key.
    decoder=json.JSONDecoder()
    for i,c in enumerate(text):
        if c!='{': continue
        try: value,end=decoder.raw_decode(text[i:])
        except ValueError: continue
        if isinstance(value,dict) and 'answers' in value and 'status' in value and not text[i+end:].strip(): return value
    return None

def equal(a,b,key):
    if b is None: return a is None
    if a is None or isinstance(a,bool): return False
    if key.endswith('_utc') or key in {'utc_start','utc_end'}:
        try: return datetime.fromisoformat(str(a).replace('Z','+00:00')) == datetime.fromisoformat(str(b).replace('Z','+00:00'))
        except ValueError: return False
    try:
        a,b=Decimal(str(a)),Decimal(str(b))
        tolerance=Decimal('0.0001') if key.endswith(('_pct','_pp')) else Decimal('0.000001')
        if key in {'swap_count','transactions','large_count'}: tolerance=Decimal(0)
        return a.is_finite() and b.is_finite() and abs(a-b)<=tolerance
    except InvalidOperation: return a==b

def grade(report,reference,tools,failure=None):
    usable=isinstance(report,dict) and not failure
    answers=report.get('answers',{}) if usable else {}
    if not isinstance(answers,dict): answers={}
    fields={k:usable and k in answers and equal(answers[k],v,k) for k,v in reference['answers'].items()}
    status=bool(usable and report.get('status')==reference['status'])
    if reference['status']=='unavailable' and not status: fields={k:False for k in fields}
    refs=report.get('evidence_ids',[]) if usable else []
    known={t['result']['evidence_id'] for t in tools}
    valid=isinstance(refs,list) and bool(refs) and all(isinstance(r,str) and r in known for r in refs)
    return dict(fields=fields,correct=sum(fields.values()),required=len(fields),status_correct=status,
                evidence_ids_valid=bool(valid),task_pass=bool(all(fields.values()) and status and valid))
