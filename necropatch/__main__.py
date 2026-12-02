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
    serve=sub.add_parser("serve");serve.add_argument("--port",type=int,default=8765)
    for k in ("providers","projects","runs","mcp"):sub.add_parser(k)
    sub.add_parser("import-folder").add_argument("folder")
    sub.add_parser("specimen").add_argument("provider")
    for k in ("project","run","cancel"):sub.add_parser(k).add_argument("id")
    st=sub.add_parser("start");st.add_argument("project");st.add_argument("provider");st.add_argument("workflow",type=Path)
    ex=sub.add_parser("export");ex.add_argument("id");ex.add_argument("output",type=Path)
    args=ap.parse_args()
    if args.cmd=="serve":
        import uvicorn
        from .api import create_app
        uvicorn.run(create_app(),host="127.0.0.1",port=args.port);return
    if args.cmd=="mcp":
        from .mcp import serve_stdio
        serve_stdio();return
    if args.cmd=="export":
        args.output.write_bytes(api("runs/"+args.id+"/export"));return
    if args.cmd=="start":val=call("runs",{"project":args.project,"provider":args.provider,"workflow":json.loads(args.workflow.read_text(encoding="utf8"))})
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
