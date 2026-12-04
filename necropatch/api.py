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
from . import repair_agents
from .analysis import advisories
from .fixtures import calibrate,synthesize
from .github_pr import open_pull_request
from .intake import LIMIT,github,unzip
from .public import PublicSettings,RateLimiter,client_address,docker_runtime
from .runtime import Unavailable,docker,image_id
from .service import Workbench

UPLOADS={"/api/projects","/api/import/archive"}
LIMITED={"/api/runs":"runs","/api/import/github":"imports","/api/examples/rounding":"imports","/api/examples/storefront":"imports"}

def create_app(directory=None,public=None):
    app=FastAPI(title="NecroPatch",version="2.0")
    svc=Workbench(directory or os.getenv("NECROPATCH_HOME",ROOT/".necropatch"))
    settings=public or PublicSettings.from_env();limiter=RateLimiter()
    app.state.workbench=svc;app.state.public=settings;app.state.limiter=limiter
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=settings.hosts)
    @app.middleware("http")
    async def local_write(request,call_next):
        if request.method not in {"GET","HEAD","OPTIONS"}:
            origin=request.headers.get("origin")
            if origin and urlsplit(origin).netloc!=request.headers.get("host"):
                return JSONResponse({"detail":"Cross-origin write rejected"},403)
            if request.headers.get("x-necropatch")!="workbench":
                return JSONResponse({"detail":"Local workbench header required"},403)
            path=request.url.path
            if settings.enabled:
                if path in UPLOADS:return JSONResponse({"detail":"Uploads are disabled on the public instance; import a public GitHub revision"},403)
                bucket=LIMITED.get(path) or ("imports" if path.startswith("/api/specimens/") else None)
                if bucket:
                    ok,wait=limiter.allow(client_address(request,settings.trust_proxy),bucket,settings.runs_per_hour if bucket=="runs" else settings.imports_per_hour)
                    if not ok:return JSONResponse({"detail":f"Rate limit reached; retry in {wait} s"},429,headers={"Retry-After":str(wait)})
        return await call_next(request)
    async def invalid(_,e):return JSONResponse({"detail":str(e)[:500]},400)
    for typ in (ValueError,TypeError,zipfile.BadZipFile,URLError):app.add_exception_handler(typ,invalid)
    @app.exception_handler(Unavailable)
    async def unavailable(request,e):return JSONResponse({"detail":str(e)[:500]},503)
    @app.exception_handler(KeyError)
    async def missing(request,e):return JSONResponse({"detail":str(e)},404)
    @app.get("/api/providers")
    def providers():return [p.info() for p in svc.providers.values()]
    @app.get("/api/health")
    def health():
        try:engine=docker("version","--format","{{.Server.Version}}",timeout=5)
        except Exception:engine=None
        up=bool(engine and engine.returncode==0)
        return {"status":"ok" if up else "degraded","docker":up,"docker_version":engine.stdout.strip() if up else None,
                "docker_runtime":docker_runtime(),"public":settings.enabled,"active_runs":len(svc.events)}
    @app.get("/api/capabilities")
    def capabilities():
        model=None
        try:
            s=repair_agents.settings();model=s.label if s else None
        except ValueError as e:model="misconfigured: "+str(e)[:120]
        return {"public":settings.enabled,"uploads":not settings.enabled,
                "model_repair":model if settings.allow_model else None,
                "github_pull_requests":settings.allow_pull_requests and bool(os.getenv("NECROPATCH_GITHUB_TOKEN")),
                "docker_runtime":docker_runtime(),"strategies":["single","waves"],"fixture_generator":True}
    @app.post("/api/projects/{idx}/fixtures")
    def fixtures(idx:str,body:dict):
        p=svc.project(idx);provider=svc.providers[body["provider"]] if body.get("provider") else None
        result=synthesize(p["files"],body.get("entry"),browser=bool(provider and provider.browser),include_optional=body.get("include_optional") is True)
        if body.get("calibrate"):
            if not provider:raise ValueError("Calibration needs a runtime adapter")
            result["workflow"],result["dropped"]=calibrate(provider,p["files"],result["workflow"],image_id(provider.images[0]))
        return result
    @app.post("/api/examples/storefront")
    def storefront():
        example=ROOT/"specimens"/"storefront"
        files={q.relative_to(example/"src").as_posix():q.read_text(encoding="utf8") for q in (example/"src").rglob("*") if q.is_file()}
        workflow=json.loads((example/"workflow.json").read_text(encoding="utf8"))
        return svc.import_project("Storefront monolith",files,"multi-file example",provider="php5",workflow=workflow)
    @app.post("/api/runs/{idx}/pull-request")
    def pull_request(idx:str):
        if not settings.allow_pull_requests:return JSONResponse({"detail":"Pull requests are disabled on this instance"},403)
        run=svc.run(idx);record=open_pull_request(run,svc.project(run["project"]))
        svc.record(idx,"pull_request",record);return record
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
        allow_model=body.get("allow_model",False) is True
        if allow_model and not settings.allow_model:return JSONResponse({"detail":"Model repair is disabled on the public instance"},403)
        return {"id":svc.start(body["project"],body["provider"],body["workflow"],body.get("overrides"),allow_model,body.get("strategy"))}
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
