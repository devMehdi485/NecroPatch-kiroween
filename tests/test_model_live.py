import os
import time
from threading import Event

import pytest

from necropatch.__main__ import call
from necropatch.providers import discover

@pytest.mark.skipif(os.getenv("NECROPATCH_MODEL_LIVE") != "1", reason="requires live model and Docker")
def test_model_repairs_legacy_rounding():
    project = call("examples/rounding", {})
    files, cfg = project["files"], project["workflow"]
    provider = discover()[project["provider"]]
    assert provider.repair(files, cfg, []) is None
    rid = call("runs", {"project": project["id"], "provider": provider.id,
                        "workflow": cfg, "allow_model": True})["id"]
    print("Workbench comparison:", rid, flush=True)
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        run = call("runs/" + rid)
        if run["status"] not in ("queued", "running", "cancelling"):
            break
        time.sleep(2)
    else:
        call("runs/" + rid + "/cancel", {})
        pytest.fail("Timed out waiting for model verification")
    report = run["report"]
    print("Model comparison:", report.get("phase"), report.get("error"), [(a["origin"], a["verdict"]) for a in report["attempts"]])
    assert report["verdict"] == "matched", report.get("error")
    assert report["attempts"][0]["verdict"] == "divergent"
    last = report["attempts"][-1]
    assert last["origin"] == "model" and last["model"]
    heldout = {**cfg, "cases": [{"name": "Unseen credits", "steps": [
        {"amount": n} for n in (8.5, -8.5, 7.125, -0.25, 0, 11.75)
    ]}]}
    old = provider.observe(report["images"][0], files, heldout, False, Event())
    new = provider.observe(report["images"][1], last["candidate"], heldout, True, Event())
    assert old == new
