"""Production local research tools, restricted to a frozen case-specific directory."""

import fcntl
import json
import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from ..data_tools import Dataset

OPERATIONS={"coverage":"get_data_coverage","quality":"get_data_quality","daily":"get_daily_metrics",
            "period":"get_period_metrics","structure":"get_trade_structure","drivers":"compare_volume_drivers",
            "largest":"get_large_trades"}
SERVER=MCPServer("research_eval",instructions="Only this trial's frozen local data directory is accessible. No RPC, external facts or arbitrary file access. Data-quality consistency does not prove independent chain completeness.")


def query_case(root, operation, arguments):
    if operation not in OPERATIONS or not isinstance(arguments,dict): raise ValueError("Unsupported operation/arguments")
    dataset=Dataset(Path(root))
    name=OPERATIONS[operation]
    try:
        result=getattr(dataset,name)(**arguments)
    except (ValueError,OSError,TypeError) as exc:
        result={"status":"unavailable","reason":str(exc),"reason_code":getattr(exc,"code","invalid_query"),
                "data_quality":dataset.failure_quality(name,arguments,exc),"source_refs":[]}
    # Preserve full results locally; omit only duplicated numerical fact rows in the model view.
    return result


def invoke(root, log, operation, arguments, phase):
    with Path(log).open("a+") as stream:
        fcntl.flock(stream,fcntl.LOCK_EX); stream.seek(0)
        previous=[json.loads(l) for l in stream if l.strip()]
        key=json.dumps([operation,arguments],sort_keys=True)
        old=next((r for r in previous if r["key"]==key),None)
        if len(previous)>=8 or (phase=="draft" and sum(r["phase"]=="draft" for r in previous)>=5):
            result={"status":"unavailable","reason_code":"tool_budget_exceeded","source_refs":[]}
        elif old:
            result={**old["result"],"duplicate_query":True}
        else:
            try: result=query_case(root,operation,arguments)
            except (ValueError,TypeError) as exc: result={"status":"unavailable","reason":str(exc),"source_refs":[]}
        identifier=f"query:{len(previous)+1}"
        result={**result,"evidence_id":identifier}
        stream.seek(0,2); stream.write(json.dumps(dict(operation=operation,arguments=arguments,phase=phase,key=key,result=result),ensure_ascii=False)+"\n"); stream.flush()
    return {k:v for k,v in result.items() if k!="facts"}


@SERVER.tool()
def query(operation: str, arguments: dict) -> dict:
    """Read local raw evidence. Operations/arguments: coverage {}; quality {start,end}; daily {day}; period {start,end} includes aggregate and daily metrics; structure {start,end,top_k:3} includes size/direction and top-hour concentration; drivers {a_start,a_end,b_start,b_end} decomposes volume change; largest {day,limit:1..5}. Dates YYYY-MM-DD, UTC, end exclusive. Check returned data_quality and unavailable reasons. All groups have identical access; no other files, RPC or identities can be queried. Tool outputs include evidence_id query:N. Duplicate calls consume budget and reuse recorded evidence."""
    phase=Path(os.environ["EXPERIMENT_PHASE"]).read_text().strip()
    return invoke(os.environ["EXPERIMENT_DATA_ROOT"],os.environ["EXPERIMENT_TOOL_LOG"],operation,arguments,phase)


if __name__=="__main__": SERVER.run(transport="stdio")
