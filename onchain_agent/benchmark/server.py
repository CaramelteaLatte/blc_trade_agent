"""One fixed packet; no RPC, files, memory, SQL or arbitrary execution exposed."""

import fcntl
import json
import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from .tools import analyze as calculate

mcp = MCPServer("benchmark", instructions="Only the supplied packet is accessible. Validate quality before calculation. No extra data, identity inference or predictions.")


def invoke(packet, log_path, arguments, origin="model", budget=8):
    # Both the MCP process and bounded host-review use this same locked budget.
    with Path(log_path).open("a+") as stream:
        fcntl.flock(stream,fcntl.LOCK_EX)
        stream.seek(0)
        calls = [json.loads(line) for line in stream if line.strip()]
        if len(calls) >= budget:
            result={"status":"unavailable","reason_code":"tool_budget_exceeded","metrics":{}}
        else:
            try:
                result=calculate(packet,**arguments)
            except (ValueError,TypeError,KeyError) as exc:
                result={"status":"unavailable","reason_code":"invalid_arguments","reason":str(exc),"metrics":{}}
        stream.seek(0,2)
        stream.write(json.dumps({"arguments":arguments,"result":result,"origin":origin})+"\n")
        stream.flush()
        return result


@mcp.tool()
def analyze(operation: str, groups: list[str], limit: int=3, row_id: str="") -> dict:
    """Compute on the fixed packet only. operation: quality, lookup, totals, largest, hours, attribution. groups: packet group IDs, attribution uses ordered [A,B]. largest/hours limit 1–3 (default 3); lookup requires row_id. Totals include Swap/transaction counts, volume/mean, large count/frequency, buy/sell/net USDC; hours compares large and ordinary concentration; attribution decomposes volume change. Invalid/missing/incomplete/duplicate data is unavailable."""
    packet=json.loads(Path(os.environ["BENCHMARK_PACKET"]).read_text())
    return invoke(packet,os.environ["BENCHMARK_TOOL_LOG"],dict(operation=operation,groups=groups,limit=limit,row_id=row_id))


if __name__=="__main__":
    mcp.run(transport="stdio")
