# Compatible with CPython 2.7 and 3.13. Runs only inside the disposable worker.
from __future__ import print_function
import json, os, subprocess, sys, shutil, sqlite3, tempfile, time
try:
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError
except ImportError:
    from urllib2 import Request, urlopen, HTTPError

def decode(raw):
    text=raw.decode("utf8")
    try:return json.loads(text)
    except ValueError:return text

cfg=json.load(open("../fixture.json"))
base=os.getcwd()
cases=[]
for case in cfg["cases"]:
    dest=tempfile.mkdtemp()
    shutil.copytree(base,os.path.join(dest,"repo"))
    os.chdir(os.path.join(dest,"repo"))
    steps=[];server=None
    try:
        if cfg.get("seed_sql"):
            db=sqlite3.connect(cfg["database"])
            try:db.executescript(cfg["seed_sql"]);db.commit()
            finally:db.close()
        if cfg.get("mode")=="http":
            server=subprocess.Popen([sys.executable,cfg["entry"]],stdout=open(os.devnull,"w"),stderr=sys.stderr)
            import socket
            for attempt in range(60):
                try:
                    sock=socket.create_connection(("127.0.0.1",8080),.2);sock.close();break
                except socket.error:time.sleep(.1)
        for step in case["steps"]:
            if server:
                req=Request("http://127.0.0.1:8080"+step["path"],json.dumps(step["body"]).encode() if "body" in step else None,{"Content-Type":"application/json"})
                req.get_method=lambda:step.get("method","GET")
                try:res=urlopen(req,timeout=4)
                except HTTPError as e:res=e
                obs={"status":res.getcode(),"output":decode(res.read())}
            else:
                p=subprocess.Popen([sys.executable,cfg["entry"]],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                out,err=p.communicate(json.dumps(step).encode())
                obs={"exit":p.returncode,"output":decode(out),"stderr":err.decode("utf8","replace")}
            if cfg.get("table"):
                db=sqlite3.connect(cfg["database"])
                try:obs["ledger"]=sorted([list(r) for r in db.execute('select * from "'+cfg["table"]+'"')],key=lambda r:json.dumps(r))
                finally:db.close()
            steps.append(obs)
    finally:
        if server:server.terminate();server.wait()
        os.chdir(base);shutil.rmtree(dest)
    cases.append({"case":case["name"],"steps":steps})
print(json.dumps(cases))
