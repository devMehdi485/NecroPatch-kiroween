import argparse
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.request import Request,urlopen
from .intake import ignored,LIMIT

def api(path,body=None,method=None):
    base=os.environ.get("NECROPATCH_URL","http://127.0.0.1:8765")
    data=json.dumps(body).encode() if body is not None else None
    req=Request(base+"/api/"+path,data=data,method=method,headers={"Content-Type":"application/json","X-Necropatch":"workbench"})
    with urlopen(req,timeout=60) as res:return res.read()

def call(path,body=None):return json.loads(api(path,body))
def folder_payload(folder):
    root=Path(folder).resolve(strict=True);files={};size=0
    for directory,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=[d for d in dirs if not ignored(d) and not (Path(directory)/d).is_symlink() and not (Path(directory)/d).is_junction()]
        for n in names:
            p=Path(directory)/n;rel=p.relative_to(root).as_posix()
            if ignored(rel) or p.is_symlink() or not p.is_file() or p.stat().st_size>1024*1024:continue
            try:text=p.read_bytes().decode("utf-8-sig")
            except UnicodeError:continue
            if "\0" in text:continue
            size+=len(text.encode())
            if size>LIMIT:raise ValueError("Folder exceeds import limit")
            files[rel]=text
    return {"name":root.name,"files":files}

def main():
    ap=argparse.ArgumentParser(prog="necropatch");sub=ap.add_subparsers(dest="cmd",required=True)
    serve=sub.add_parser("serve");serve.add_argument("--port",type=int,default=8765);serve.add_argument("--host",default="127.0.0.1")
    for k in ("providers","projects","runs","mcp","health","capabilities"):sub.add_parser(k)
    sub.add_parser("import-folder").add_argument("folder")
    sub.add_parser("specimen").add_argument("provider")
    for k in ("project","run","cancel","pull-request"):sub.add_parser(k).add_argument("id")
    st=sub.add_parser("start");st.add_argument("project");st.add_argument("provider");st.add_argument("workflow",type=Path);st.add_argument("--strategy",choices=["single","waves"])
    fx=sub.add_parser("fixtures");fx.add_argument("project");fx.add_argument("--provider");fx.add_argument("--entry");fx.add_argument("--calibrate",action="store_true")
    ex=sub.add_parser("export");ex.add_argument("id");ex.add_argument("output",type=Path)
    sub.add_parser("shadow",add_help=False)
    args,rest=ap.parse_known_args()
    if args.cmd=="shadow":
        from .shadow import main as shadow
        shadow(rest);return
    if rest:ap.error("unrecognized arguments: "+" ".join(rest))
    if args.cmd=="serve":
        import uvicorn
        from .api import create_app
        if args.host not in ("127.0.0.1","localhost","::1") and os.getenv("NECROPATCH_PUBLIC")!="1":
            sys.exit("Binding beyond loopback requires NECROPATCH_PUBLIC=1 and NECROPATCH_ALLOWED_HOSTS")
        uvicorn.run(create_app(),host=args.host,port=args.port,proxy_headers=os.getenv("NECROPATCH_TRUST_PROXY")=="1");return
    if args.cmd=="mcp":
        from .mcp import serve_stdio
        serve_stdio();return
    if args.cmd=="export":
        args.output.write_bytes(api("runs/"+args.id+"/export"));return
    if args.cmd=="start":val=call("runs",{"project":args.project,"provider":args.provider,"workflow":json.loads(args.workflow.read_text(encoding="utf8")),"strategy":args.strategy})
    elif args.cmd=="fixtures":val=call("projects/"+args.project+"/fixtures",{"provider":args.provider,"entry":args.entry,"calibrate":args.calibrate})
    elif args.cmd=="pull-request":val=call("runs/"+args.id+"/pull-request",{})
    elif args.cmd=="import-folder":val=call("projects",folder_payload(args.folder))
    elif args.cmd=="specimen":val=call("specimens/"+args.provider,{})
    elif args.cmd=="project":val=call("projects/"+args.id)
    elif args.cmd=="run":val=call("runs/"+args.id)
    elif args.cmd=="cancel":val=call("runs/"+args.id+"/cancel",{})
    else:val=call(args.cmd)
    print(json.dumps(val,indent=2))
if __name__=="__main__":
    try:main()
    except HTTPError as e:sys.exit(e.read().decode())
    except (URLError,ValueError,OSError) as e:sys.exit(str(e))
