"""Live Docker and replay tests."""
import io,json,os,subprocess,sys,time,zipfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from necropatch.api import create_app
from necropatch.providers import discover
from necropatch.service import Workbench

pytestmark=pytest.mark.skipif(os.environ.get("NECROPATCH_LIVE")!="1",reason="requires prepared Docker runtime images")

@pytest.mark.parametrize("key",["php5","python2","jquery","ruby2","php5-service","python2-service"])
def test_migration_and_export(tmp_path,key):
    client=TestClient(create_app(tmp_path/"db"))
    headers={"X-Necropatch":"workbench"}
    project=client.post("/api/specimens/"+key,headers=headers).json()
    cfg=project["workflow"]
    runid=client.post("/api/runs",headers=headers,json={"project":project["id"],"provider":key,"workflow":cfg}).json()["id"]
    client.app.state.workbench.pool.shutdown(wait=True)
    run=client.get("/api/runs/"+runid).json();r=run["report"]
    print(key,run["status"],r.get("error"),[(a["verdict"],a.get("changes",[])[:1]) for a in r["attempts"]])
    assert r["verdict"]=="matched",r.get("error") or r["attempts"][-1].get("changes")
    if key in ("php5","python2","php5-service","python2-service"):
        assert r["attempts"][0]["verdict"]=="divergent"
    if key=="ruby2":
        assert "File.exist?(" in r["attempts"][-1]["candidate"]["release.rb"]
        assert [s["output"]["available"] for s in r["baseline"][0]["steps"]]==[True,False]
    if key.endswith("-service"):
        assert "@app.post" in r["attempts"][-1]["candidate"]["necropatch_gateway.py"]
    if key=="php5":
        obs=r["attempts"][0]["observations"][0]["steps"][-1]
        assert obs["output"]==r["baseline"][0]["steps"][-1]["output"]
        assert len(obs["ledger"])==2
    bundle=client.get("/api/runs/"+runid+"/export").content
    dest=tmp_path/"export";zipfile.ZipFile(io.BytesIO(bundle)).extractall(dest)
    env={**os.environ,"PYTHONPATH":str(Path(__file__).resolve().parents[1]/".deps")}
    p=subprocess.run([sys.executable,"replay.py"],cwd=dest,env=env,capture_output=True,text=True,timeout=180)
    assert p.returncode==0,p.stderr+p.stdout

def test_blind_browser_regression(tmp_path):
    svc=Workbench(tmp_path);adapter=svc.providers["jquery"];files,cfg=adapter.specimen()
    # Import as an independent folder snapshot; candidate still shows Submitted but sends twice.
    files["checkout.js"]+="\n// Customer revision\n"
    p=svc.import_project("External dispatch workflow",files)
    ts=adapter.migrate(files,cfg)["checkout.ts"]+'\n$("#panel").on("click", "#send", submitOrder);'
    rid=svc.start(p["id"],"jquery",cfg,{"checkout.ts":ts});svc.pool.shutdown(wait=True)
    r=svc.run(rid)["report"]
    assert r["verdict"]=="divergent",r.get("error") or r
    changes=r["attempts"][0]["changes"]
    assert any("requests" in x["path"] for x in changes)
    assert not any(".dom" in x["path"] for x in changes)


@pytest.mark.parametrize("provider,entry,source", [
    ("python2", "serve.py", """
import json
import sqlite3
try:
    from http.server import BaseHTTPRequestHandler, HTTPServer
except ImportError:
    from BaseHTTPServer import BaseHTTPRequestHandler, HTTPServer

class Balance(BaseHTTPRequestHandler):
    def do_GET(self):
        db = sqlite3.connect('ledger.db')
        balance = db.execute('SELECT amount FROM ledger').fetchone()[0]
        db.close()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({'balance': balance}).encode('utf8'))

HTTPServer(('127.0.0.1', 8080), Balance).serve_forever()
"""),
    ("php5", "serve.php", """<?php
$db = new PDO('sqlite:ledger.db');
$balance = $db->query('SELECT amount FROM ledger')->fetchColumn();
echo json_encode(array('balance' => (int) $balance));
"""),
])
def test_seeded_http_balance(tmp_path, provider, entry, source):
    svc = Workbench(tmp_path)
    project = svc.import_project("Balance API", {entry: source})
    workflow = {
        "entry": entry, "mode": "http", "database": "ledger.db", "table": "ledger",
        "seed_sql": "CREATE TABLE ledger(amount INTEGER); INSERT INTO ledger VALUES(42);",
        "cases": [{"name": "Read balance", "steps": [{"method": "GET", "path": "/balance"}]}],
    }
    run_id = svc.start(project["id"], provider, workflow)
    svc.pool.shutdown(wait=True)
    report = svc.run(run_id)["report"]
    assert report["verdict"] == "matched", report.get("error") or report["attempts"]
    observation = report["baseline"][0]["steps"][0]
    assert observation["status"] == 200
    assert observation["output"] == {"balance": 42}
    assert len(observation["ledger"]) == 1
