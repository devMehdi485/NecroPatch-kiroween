import io
import json
import zipfile
from threading import Event
from fastapi.testclient import TestClient
import pytest
from necropatch.analysis import scan,packages
from necropatch.api import create_app
from necropatch.intake import snapshot,unzip
from necropatch.providers import discover
from necropatch.service import difference,require_observations
from necropatch.runtime import Unavailable

def test_six_languages():
    files={"entry.js":"import {fee} from './fee.js'; fee();","fee.js":"export function fee(){return 2}","Order.java":"class Order { int fee(){return 2;} }","fees.py":"def fee(x):\n    if x: return 3","order.php":"<?php function pay($x){if ($x) return 1;}","bill.rb":"def pay(x)\n  x\nend","Order.cs":"class Fee { int Cost(){return 5;} }","notes.txt":"unparsed"}
    a=scan(files)
    assert sum(f["status"]=="parsed" for f in a["files"])==7
    assert a["edges"][0]["target"]=="fee.js"
    assert a["rules"] and a["dead_candidates"]
    assert scan({"broken.py":"def f("})["files"][0]["status"]=="partial parse"

def test_lockfiles_and_coverage():
    p,g=packages({"requirements.txt":"a==1.0\nb>=1","composer.lock":'{"packages":[{"name":"x/y","version":"v1.0"}]}'})
    assert len(p)==2 and len(g)==1

@pytest.mark.parametrize("name",["../outside","/foo","C:/a","a\\b","CON.txt","file:stream"])
def test_snapshot_paths(name):
    with pytest.raises(ValueError):snapshot({name:"x"})

def test_archive_limits():
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:z.writestr("../outside","oops")
    with pytest.raises(ValueError):unzip(buf.getvalue())

def test_observer_gaps_and_changes():
    cfg={"cases":[{"name":"retry","steps":[1]}],"table":"postings"}
    with pytest.raises(Unavailable):require_observations([{"case":"retry","steps":[{"exit":0,"output":"ok","stderr":""}]}],cfg,False)
    assert list(difference({"ledger":[1]},{"ledger":[1,1]}))==[{"path":"$.ledger[1]","kind":"added","before":None,"after":1}]

def test_http_lifecycle(tmp_path,monkeypatch):
    import necropatch.service as engine
    monkeypatch.setattr(engine,"image_id",lambda tag: (_ for _ in ()).throw(Unavailable("offline")))
    app=create_app(tmp_path);c=TestClient(app);h={"X-Necropatch":"workbench"}
    assert c.post("/api/specimens/php5").status_code==403
    assert c.post("/api/specimens/php5",headers={**h,"Origin":"http://other"}).status_code==403
    p=c.post("/api/specimens/php5",headers=h).json()
    rid=c.post("/api/runs",headers=h,json={"project":p["id"],"provider":p["provider"],"workflow":p["workflow"]}).json()["id"]
    app.state.workbench.pool.shutdown(wait=True)
    assert c.get("/api/runs/"+rid).json()["status"]=="inconclusive"
    d=c.post("/api/runs/"+rid+"/reviews",headers=h,json={"disposition":"investigate","reason":"offline"}).json()
    assert d["report"]["verdict"]=="insufficient evidence" and len(d["reviews"])==1
    assert "evidence.json" in zipfile.ZipFile(io.BytesIO(c.get("/api/runs/"+rid+"/export").content)).namelist()
    assert TestClient(create_app(tmp_path)).get("/api/runs/"+rid).json()["reviews"]==d["reviews"]

def test_trusted_plugin_discovery(tmp_path):
    (tmp_path/"new_adapter.py").write_text("from necropatch.providers import RuntimeProvider\nPROVIDER=RuntimeProvider('extra','Extra','Old','New',('old','new'),'script.py','python ../observer.py','allocation')",encoding="utf8")
    assert discover(tmp_path)["extra"].info()["id"]=="extra"

def test_mcp_contract():
    from necropatch.mcp import handle
    assert len(handle({"id":1,"method":"tools/list"})["result"]["tools"])==5
    assert handle({"method":"notifications/initialized"}) is None
