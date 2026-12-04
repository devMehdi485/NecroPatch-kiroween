"""Exercise the packaged UI, CLI and stdio bridge against one production HTTP process."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.request import Request,urlopen
import pytest
from necropatch import ROOT

@pytest.mark.skipif(os.environ.get("NECROPATCH_LIVE")!="1",reason="requires compiled UI, Playwright Chromium and Docker")
def test_external_adapter_through_all_interfaces(tmp_path):
    from playwright.sync_api import sync_playwright
    # Install the same application in a clean directory. The additional adapter
    # reuses the script runner and requires no route, UI, or schema changes.
    install=tmp_path/"install";install.mkdir()
    for item in ("necropatch","workers","specimens","web/dist"):
        shutil.copytree(ROOT/item,install/item,ignore=shutil.ignore_patterns("__pycache__","node_modules"))
    (install/"necropatch/plugins/settlement.py").write_text(
        "from necropatch.providers import RuntimeProvider\n"
        "PROVIDER=RuntimeProvider('settlement','Settlement checks','Legacy settlement','Current settlement',"
        "('python:2.7.18-slim-buster','python:3.13.9-slim'),'script.py','python ../observer.py','allocation')",encoding="utf8")
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    env={**os.environ,"NECROPATCH_HOME":str(tmp_path/"db"),"NECROPATCH_URL":base,"PYTHONPATH":str(ROOT/".deps")}
    command=[sys.executable,"-m","necropatch"]
    def cli(*args):return json.loads(subprocess.check_output([*command,*args],cwd=install,env=env,timeout=45))
    def mcp(name,args):
        messages=[{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}},{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":name,"arguments":args}}]
        p=subprocess.run([*command,"mcp"],input="".join(json.dumps(m)+"\n" for m in messages),capture_output=True,check=True,text=True,cwd=install,env=env,timeout=45)
        response=json.loads(p.stdout.splitlines()[-1])["result"]
        assert not response.get("isError"),response
        return json.loads(response["content"][0]["text"])
    srv=subprocess.Popen([*command,"serve","--port",str(port)],cwd=install,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        until=time.monotonic()+30
        while time.monotonic()<until:
            try:
                with urlopen(base+"/api/providers",timeout=1):break
            except OSError:time.sleep(.2)
        assert any(p["id"]=="settlement" for p in cli("providers"))
        assert any(p["id"]=="settlement" for p in mcp("providers",{}))
        independent=tmp_path/"customer-orders";independent.mkdir()
        (independent/"settle.py").write_text("import sys,json\nx=json.load(sys.stdin)\nprint(json.dumps({'net': x['amount'] - x['discount']}))\n",encoding="utf8")
        (independent/"fees.py").write_text("def waived(amount):\n    if amount < 10:\n        return True\n    return False\n",encoding="utf8")
        project=cli("import-folder",str(independent));pid=project["id"]
        assert mcp("analyze",{"project":pid})["files"][0]["status"]=="parsed"
        workflow={"entry":"settle.py","mode":"cli","cases":[{"name":"Customer credit","steps":[{"amount":1000,"discount":75}]}]}
        rid=mcp("verify",{"project":pid,"provider":"settlement","workflow":workflow})["id"]
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            page=browser.new_page(viewport={"width":1400,"height":900})
            page.goto(base);page.get_by_role("heading",name="Migration workbench").wait_for()
            expected_cards = sum(p["architecture"] == "same-interface" for p in cli("providers"))
            assert page.get_by_role("button",name="Open specimen").count()==expected_cards
            page.get_by_role("button",name="Repositories",exact=True).click()
            page.get_by_role("button",name="customer-orders",exact=False).click()
            page.get_by_label("Focus file").select_option("fees.py")
            graph = page.get_by_role("group",name="Dependency and risk graph")
            graph.get_by_role("button",name="Rule amount < 10").click()
            page.get_by_role("button",name="Open source at line 2").click()
            assert "if amount < 10" in page.locator(".source .highlight").inner_text()
            page.get_by_role("button",name="Analysis",exact=True).click()
            page.get_by_label("Focus file").select_option("fees.py")
            page.get_by_role("button",name="Dead code",exact=True).click()
            graph.get_by_role("button",name="Dead code waived").wait_for()
            page.get_by_role("button",name="Verification",exact=True).click()
            page.get_by_label("Runtime adapter").select_option("settlement")
            page.get_by_label("Workflow and fixtures").fill(json.dumps(workflow))
            page.get_by_role("button",name="Run verification").click()
            page.get_by_role("link",name="Export replay bundle").wait_for(timeout=120000)
            page.get_by_text("matched",exact=True).first.wait_for()
            page.get_by_label("Rationale").fill("Independent invoice fixture reviewed.")
            page.get_by_role("button",name="Record decision").click()
            page.get_by_text("Independent invoice fixture reviewed.",exact=False).last.wait_for()
            page.reload();page.get_by_role("link",name="Export replay bundle").wait_for()
            page.get_by_role("button",name="Overview",exact=True).click()
            page.get_by_role("button",name="Run All 3 Specimens").click()
            comparisons = page.locator(".demo-results article")
            for specimen in ("Invoice","Allocation","Checkout"):
                result = comparisons.filter(has_text=specimen)
                result.get_by_text("matched",exact=True).wait_for(timeout=180000)
                assert "/run/" in result.get_by_role("link",name="Inspect comparison").get_attribute("href")
            page.reload()
            assert page.locator(".demo-results").get_by_text("matched",exact=True).count() == 3
            browser.close()
        evidence=mcp("evidence",{"run":rid})
        assert evidence["report"]["verdict"]=="matched" and evidence["report"]["baseline"][0]["steps"][0]["output"]=={"net":925}
    finally:srv.terminate();srv.wait(timeout=15)
