"""A trusted provider is a Python module exporting PROVIDER in plugins/."""
import importlib.util
import json
import re
from dataclasses import dataclass
from pathlib import Path
from . import ROOT
from .intake import safe_path
from .runtime import execute

@dataclass
class RuntimeProvider:
    id: str
    label: str
    legacy: str
    target: str
    images: tuple
    harness: str
    invocation: str
    example: str
    browser: bool=False
    architecture = "same-interface"
    demo = False
    def info(self):
        template=ROOT/"specimens"/self.example/"workflow.json"
        return {"id":self.id,"label":self.label,"legacy":self.legacy,"target":self.target,"browser":self.browser,"example":self.example,"images":self.images,"architecture":self.architecture,"demo":self.demo,"template":json.loads(template.read_text(encoding="utf8")) if template.is_file() else None}
    def specimen(self):
        folder=ROOT/"specimens"/self.example
        files={p.relative_to(folder/"src").as_posix():p.read_text(encoding="utf8") for p in (folder/"src").rglob("*") if p.is_file()}
        return files,json.loads((folder/"workflow.json").read_text(encoding="utf8"))
    def validate(self,files,cfg):
        if safe_path(cfg.get("entry")) not in files:raise ValueError("Entry point is absent from snapshot")
        if cfg.get("mode","cli") not in (("browser",) if self.browser else ("cli","http")):raise ValueError("Unsupported workflow mode")
        cases=cfg.get("cases")
        if not isinstance(cases,list) or not 1<=len(cases)<=30:raise ValueError("Supply 1–30 cases")
        names=set()
        for c in cases:
            if not isinstance(c,dict) or not isinstance(c.get("name"),str) or not c["name"] or c["name"] in names:raise ValueError("Cases require distinct names")
            names.add(c["name"])
            if not isinstance(c.get("steps"),list) or not 1<=len(c["steps"])<=30:raise ValueError("Each case requires 1–30 steps")
            if cfg.get("mode")=="http" and any(not isinstance(s,dict) or not re.fullmatch(r"/(?!/)[^\r\n]*",str(s.get("path",""))) for s in c["steps"]):raise ValueError("Use relative HTTP request paths")
        if cfg.get("seed_sql"):
            if self.browser or not isinstance(cfg["seed_sql"],str):raise ValueError("SQL seeds require a backend workflow")
            safe_path(cfg.get("database"))
        if cfg.get("table"):
            safe_path(cfg.get("database"))
            if not re.fullmatch(r"[A-Za-z_]\w*",cfg["table"]):raise ValueError("Expected a SQLite table name")
    def observe(self,image,files,cfg,target,stop):
        return execute(image,self.invocation,self.harness,files,{**cfg,"target":target},stop)
    def migrate(self,files,cfg):return dict(files)
    def repair(self,files,cfg,diff):return None

def discover(folder=None):
    providers={}
    for file in sorted((Path(folder) if folder else ROOT/"necropatch"/"plugins").glob("*.py")):
        if file.name.startswith("_"):continue
        spec=importlib.util.spec_from_file_location("necropatch_plugin_"+file.stem,file)
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        p=mod.PROVIDER
        if not isinstance(p,RuntimeProvider) or not re.fullmatch("[a-z][a-z0-9-]*",p.id) or p.id in providers:raise ValueError("Invalid adapter "+file.name)
        providers[p.id]=p
    return providers
