import json
import os
import zipfile
from urllib.error import URLError
from urllib.parse import urlsplit
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from . import ROOT
from .analysis import advisories
from .intake import LIMIT,github,unzip
from .service import Workbench

def create_app(directory=None):
    app=FastAPI(title="NecroPatch",version="1.0")
    svc=Workbench(directory or os.getenv("NECROPATCH_HOME",ROOT/".necropatch"))
    app.state.workbench=svc
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","[::1]","testserver"])
    @app.middleware("http")
    async def local_write(request,call_next):
        if request.method not in {"GET","HEAD","OPTIONS"}:
            origin=request.headers.get("origin")
            if origin and urlsplit(origin).netloc!=request.headers.get("host"):
                return JSONResponse({"detail":"Cross-origin write rejected"},403)
            if request.headers.get("x-necropatch")!="workbench":
                return JSONResponse({"detail":"Local workbench header required"},403)
        return await call_next(request)
    async def invalid(_,e):return JSONResponse({"detail":str(e)[:500]},400)
    for typ in (ValueError,TypeError,zipfile.BadZipFile,URLError):app.add_exception_handler(typ,invalid)
    @app.exception_handler(KeyError)
    async def missing(request,e):return JSONResponse({"detail":str(e)},404)
    @app.get("/api/providers")
    def providers():return [p.info() for p in svc.providers.values()]
    @app.get("/api/projects")
    def projects():return svc.projects()
    @app.get("/api/projects/{idx}")
    def project(idx:str):return svc.project(idx)
    @app.post("/api/specimens/{provider}")
    def specimen(provider:str):
        p=svc.providers[provider];files,cfg=p.specimen()
        return svc.import_project(p.example.title(),files,"specimen",provider=provider,workflow=cfg)
    @app.post("/api/examples/rounding")
    def rounding():
        example = ROOT / "specimens" / "rounding"
        source = (example / "src/credit.py").read_text(encoding="utf8")
        workflow = json.loads((example / "workflow.json").read_text(encoding="utf8"))
        return svc.import_project("Credit rounding", {"credit.py":source}, "model example",
                                  provider="python2", workflow=workflow)
    @app.post("/api/projects")
    def create(body:dict):return svc.import_project(body.get("name","Imported repository"),body["files"],skipped=body.get("skipped",[]))
    @app.post("/api/projects/{idx}/rules")
    def rule_review(idx:str,body:dict):return svc.review_rule(idx,body)
    @app.post("/api/import/github")
    def git_import(body:dict):
        files,skipped=github(body["repo"],body["commit"])
        return svc.import_project(body["repo"],files,"github@"+body["commit"],skipped)
    @app.post("/api/import/archive")
    async def archive(request:Request,name:str="Imported archive"):
        chunks=bytearray()
        async for chunk in request.stream():
            chunks.extend(chunk)
            if len(chunks)>LIMIT:raise ValueError("Archive exceeds 16 MiB")
        files,skipped=await run_in_threadpool(unzip,bytes(chunks))
        return await run_in_threadpool(svc.import_project,name,files,"archive",skipped)
    @app.post("/api/projects/{idx}/advisories")
    def check(idx:str):
        p=svc.project(idx);a=p["analysis"];a["advisories"]=advisories(a["packages"])
        with svc.db() as c:c.execute("UPDATE projects SET analysis=? WHERE id=?",(json.dumps(a),idx))
        return a["advisories"]
    @app.get("/api/runs")
    def runs(project:str|None=None):return svc.runs(project)
    @app.post("/api/runs",status_code=202)
    def start(body:dict):
        return {"id":svc.start(body["project"],body["provider"],body["workflow"],body.get("overrides"),body.get("allow_model",False) is True)}
    @app.get("/api/runs/{idx}")
    def run(idx:str):return svc.run(idx)
    @app.post("/api/runs/{idx}/cancel")
    def cancel(idx:str):return svc.cancel(idx)
    @app.post("/api/runs/{idx}/reviews")
    def review(idx:str,body:dict):return svc.review(idx,body["disposition"],body["reason"])
    @app.get("/api/runs/{idx}/export")
    def export(idx:str):return Response(svc.export(idx),media_type="application/zip",headers={"Content-Disposition":f'attachment; filename="necropatch-{idx[:8]}.zip"'})
    if (ROOT/"web"/"dist"/"index.html").exists():app.mount("/",StaticFiles(directory=ROOT/"web"/"dist",html=True),name="workbench")
    return app
