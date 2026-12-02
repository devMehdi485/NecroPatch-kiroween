"""Replay an extracted migration evidence bundle against its pinned image IDs."""
import json
from pathlib import Path
from threading import Event
from necropatch.intake import digest
from necropatch.providers import discover
from necropatch.service import require_observations,difference

def main():
    root=Path(__file__).parent
    r=json.loads((root/"evidence.json").read_text(encoding="utf8"))["report"]
    if not r.get("baseline") or not r["attempts"]:raise SystemExit("Insufficient recorded evidence")
    provider=discover()[r["provider"]];cfg=r["workflow"]
    if digest(cfg)!=r["fixture"] or digest(r["baseline"])!=r["baseline_digest"]:raise SystemExit("Fixture or baseline digest mismatch")
    a=r["attempts"][-1]
    for where,expected,img,target in [("legacy",r["snapshot"],r["images"][0],False),("attempts/"+str(a["number"]),a["digest"],r["images"][1],True)]:
        base=root/where
        files={p.relative_to(base).as_posix():p.read_bytes().decode() for p in base.rglob("*") if p.is_file()}
        if digest(files)!=expected:raise SystemExit("Source digest mismatch: "+where)
        obs=provider.observe(img,files,cfg,target,Event())
        require_observations(obs,cfg,provider.browser)
        diffs=list(difference(r["baseline"],obs))
        print(where,json.dumps(diffs))
        if diffs:raise SystemExit(1)
if __name__=="__main__":main()
