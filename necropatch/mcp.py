"""Line-delimited stdio MCP bridge to the running local workbench."""
import json
import re
import sys

def schema(props):
    return {"type":"object","properties":props,"required":list(props),"additionalProperties":False}
TEXT={"type":"string"}
TOOLS=[{"name":n,"description":d,"inputSchema":schema(p)} for n,d,p in [
    ("providers","List installed migration adapters",{}),("projects","List local snapshots",{}),
    ("analyze","Read source-anchored analysis",{"project":TEXT}),
    ("verify","Start a comparison using a supplied fixture manifest",{"project":TEXT,"provider":TEXT,"workflow":{"type":"object"}}),
    ("evidence","Read the report and review history",{"run":TEXT})]]
def handle(msg):
    from .__main__ import call
    if "id" not in msg:return None
    method=msg.get("method");params=msg.get("params",{})
    reply={"jsonrpc":"2.0","id":msg["id"]}
    if method=="initialize":
        version=params.get("protocolVersion")
        result={"protocolVersion":version if version in {"2024-11-05","2025-03-26","2025-06-18","2025-11-25"} else "2025-06-18","capabilities":{"tools":{}},"serverInfo":{"name":"necropatch","version":"1.0"}}
    elif method=="ping":result={}
    elif method=="tools/list":result={"tools":TOOLS}
    elif method=="tools/call":
        name=params.get("name");args=params.get("arguments",{})
        try:
            if name in ("providers","projects"):data=call(name)
            elif name=="verify":data=call("runs",args)
            elif name in ("evidence","analyze"):
                idx=args["run" if name=="evidence" else "project"]
                if not re.fullmatch("[a-f0-9]{32}",idx):raise ValueError("Invalid identifier")
                data=call(("runs/" if name=="evidence" else "projects/")+idx)
                if name=="analyze":data=data["analysis"]
            else:raise ValueError("Unknown tool")
            result={"content":[{"type":"text","text":json.dumps(data)}]}
        except Exception as e:result={"isError":True,"content":[{"type":"text","text":str(e)}]}
    else:return {**reply,"error":{"code":-32601,"message":"Method not found"}}
    return {**reply,"result":result}
def serve_stdio():
    for line in sys.stdin:
        try:reply=handle(json.loads(line))
        except (ValueError,TypeError,AttributeError):reply={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Invalid JSON-RPC request"}}
        if reply is not None:print(json.dumps(reply),flush=True)
