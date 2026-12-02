import json
from threading import Event
from necropatch.service import Workbench
from necropatch.runtime import Unavailable

def test_cancel_and_recover(tmp_path,monkeypatch):
    svc=Workbench(tmp_path)
    a=svc.providers["php5"];files,cfg=a.specimen()
    p=svc.import_project("Example",files)
    monkeypatch.setattr("necropatch.service.image_id",lambda tag:tag)
    entered=Event()
    def observe(image,source,workflow,target,stop):
        entered.set()
        assert stop.wait(8)
        raise Unavailable("Cancelled")
    monkeypatch.setattr(a,"observe",observe)
    rid=svc.start(p["id"],a.id,cfg)
    assert entered.wait(8)
    svc.cancel(rid);svc.pool.shutdown(wait=True)
    assert svc.run(rid)["status"]=="cancelled"
    with svc.db() as c:
        c.execute("UPDATE runs SET status='running' WHERE id=?",(rid,))
    second=Workbench(tmp_path)
    assert second.run(rid)["status"]=="interrupted" and second.run(rid)["report"]["phase"]=="Interrupted"
    assert second.project(p["id"])["files"]==files

def test_optional_guarded_recipes():
    from necropatch.providers import discover
    p=discover()["jquery"];files={"test.js":"const f = callback.bind(ctx);\n$('input').unbind('blur');"}
    generated=p.migrate(files,{})["test.ts"]
    assert "callback.bind(ctx)" in generated and ".off(" in generated
