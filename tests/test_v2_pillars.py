"""Unit and integration tests for the six v2 pillars.

Offline tests use local HTTP fakes for GitHub and model providers. Tests marked
``live`` need the prepared Docker images and ``NECROPATCH_LIVE=1``.
"""
import http.client
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient

from necropatch import ROOT
from necropatch import repair_agents
from necropatch.analysis import scan
from necropatch.api import create_app
from necropatch.fixtures import calibrate, sql_schema, synthesize
from necropatch.github_pr import autopsy, open_pull_request
from necropatch.providers import discover
from necropatch.public import PublicSettings, RateLimiter
from necropatch.runtime import Unavailable
from necropatch.service import Workbench
from necropatch.shadow import ShadowProxy, cutover_ready, kit
from necropatch.topology import diagnose, plan_waves, staged_candidates

live = pytest.mark.skipif(os.environ.get("NECROPATCH_LIVE") != "1", reason="requires prepared Docker runtime images")
HEADERS = {"X-Necropatch": "workbench"}
PROVIDERS = discover()


def storefront():
    folder = ROOT / "specimens" / "storefront"
    files = {p.relative_to(folder / "src").as_posix(): p.read_text(encoding="utf8") for p in (folder / "src").rglob("*") if p.is_file()}
    return files, json.loads((folder / "workflow.json").read_text(encoding="utf8"))


class Fake:
    """A local HTTP server that records requests and answers through a callback."""

    def __init__(self, respond):
        self.calls, fake = [], self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _any(self):
                length = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(length) if length else b""
                body = json.loads(raw) if raw else None
                headers = {k.lower(): v for k, v in self.headers.items()}  # HTTP header names are case-insensitive
                fake.calls.append({"method": self.command, "path": self.path, "headers": headers, "body": body})
                status, payload = respond(self.command, self.path, body, headers)
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = _any

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


# ---------------------------------------------------------------- Pillar 1 · fixtures

def test_fixture_synthesis_reads_keys_types_and_schema():
    files, _ = PROVIDERS["php5"].specimen()
    result = synthesize(files)
    wf = result["workflow"]
    PROVIDERS["php5"].validate(files, wf)
    assert wf["entry"] == "invoice.php" and wf["table"] == "postings" and wf["database"] == "ledger.db"
    assert result["inputs"]["invoice"]["type"] == "string" and result["inputs"]["cents"]["type"] == "number"
    assert result["inputs"]["cents"]["sql_column"] == "INTEGER"
    names = {c["name"]: c for c in wf["cases"]}
    replay = names["Replay identical request"]["steps"]
    assert len(replay) == 2 and replay[0] == replay[1]
    boundaries = [s["cents"] for s in names["Boundaries for cents"]["steps"]]
    assert {0, -1, 13, -13, 13.5, 2 ** 31} <= set(boundaries)
    assert any("' OR '1'='1" == s["invoice"] for s in names["Hostile strings for invoice"]["steps"])
    assert not any(n.startswith(("Null", "Missing")) for n in names)
    assert {c["name"] for c in result["optional_cases"]} >= {"Null cents", "Missing invoice"}
    assert len(synthesize(files, include_optional=True)["workflow"]["cases"]) == len(wf["cases"]) + len(result["optional_cases"])
    assert wf["generated"] == "necropatch-autofixture-v1"


def test_fixture_routes_journeys_and_browser_forms():
    files, _ = storefront()
    result = synthesize(files)
    assert result["inputs"]["action"]["literals"] == ["signup", "order", "refund"]
    assert result["inputs"]["lines"]["type"] == "array" and result["workflow"]["table"] == "journal"
    journey = next(c for c in result["workflow"]["cases"] if c["name"] == "Journey through action")["steps"]
    assert [s["action"] for s in journey] == ["signup", "order", "refund", "refund", "unknown"]
    ruby, _ = PROVIDERS["ruby2"].specimen()
    assert synthesize(ruby)["inputs"]["channel"]["literals"] == ["stable"]
    html, _ = PROVIDERS["jquery"].specimen()
    browser = synthesize(html, browser=True)["workflow"]
    PROVIDERS["jquery"].validate(html, browser)
    assert browser["mode"] == "browser" and any(s.get("selector") == "#send" for c in browser["cases"] for s in c["steps"])
    with pytest.raises(ValueError):
        synthesize({"notes.txt": "no entry point"})


def test_sql_schema_parses_constraints_and_inserts():
    schema = sql_schema({"a.py": "sqlite3.connect('shop.db')\nCREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, "
                                 "email TEXT REFERENCES accounts(email), cents INTEGER, FOREIGN KEY (email) REFERENCES accounts(email))\n"
                                 "INSERT INTO orders VALUES (1)\nINSERT OR IGNORE INTO orders VALUES (2)"})
    assert schema["database"] == "shop.db"
    assert schema["tables"]["orders"] == {"id": "TEXT", "email": "TEXT", "cents": "INTEGER"}
    assert schema["inserts"]["orders"] == 2


def test_calibration_drops_crashing_noisy_and_unstable_cases():
    files, _ = PROVIDERS["python2"].specimen()
    workflow = {"entry": "allocate.py", "mode": "cli", "cases": [
        {"name": "clean", "steps": [{"total": 7, "units": 7}]},
        {"name": "warns", "steps": [{"total": 1, "units": 1}]},
        {"name": "crashes", "steps": [{"total": 2, "units": 2}]},
        {"name": "flaky", "steps": [{"total": 3, "units": 3}]}]}
    calls = {"n": 0}

    class Probe:
        browser = False

        def validate(self, files, cfg):
            pass

        def observe(self, image, files, cfg, target, stop):
            calls["n"] += 1
            if any(c["name"] == "crashes" for c in cfg["cases"]):
                if len(cfg["cases"]) > 1:
                    raise Unavailable("worker failed")
                return None and []
            out = []
            for c in cfg["cases"]:
                step = {"exit": 0, "output": {"share": 1}, "stderr": "Warning" if c["name"] == "warns" else ""}
                if c["name"] == "flaky":
                    step["output"] = {"share": calls["n"]}
                out.append({"case": c["name"], "steps": [step]})
            return out

    kept, dropped = calibrate(Probe(), files, workflow, "legacy")
    assert [c["name"] for c in kept["cases"]] == ["clean"]
    assert {d["case"]: d["reason"] for d in dropped} == {
        "warns": "legacy error or warning output", "crashes": "legacy worker failed", "flaky": "legacy output is not reproducible"}


def test_fixture_endpoint(tmp_path):
    client = TestClient(create_app(tmp_path))
    project = client.post("/api/specimens/php5", headers=HEADERS).json()
    result = client.post(f"/api/projects/{project['id']}/fixtures", headers=HEADERS, json={"provider": "php5"}).json()
    assert result["workflow"]["entry"] == "invoice.php" and result["workflow"]["cases"]


@live
@pytest.mark.parametrize("key", ["php5", "python2"])
def test_generated_fixtures_catch_and_verify_regressions(tmp_path, key):
    svc = Workbench(tmp_path)
    provider = svc.providers[key]
    files, _ = provider.specimen()
    project = svc.import_project("Generated " + key, files)  # no workflow supplied
    workflow, _ = calibrate(provider, files, synthesize(files)["workflow"], provider_image(provider))
    run = svc.start(project["id"], key, workflow)
    svc.pool.shutdown(wait=True)
    report = svc.run(run)["report"]
    assert report["attempts"][0]["verdict"] == "divergent", report.get("error")
    assert report["verdict"] == "matched", report["attempts"][-1].get("changes")


def provider_image(provider):
    from necropatch.runtime import image_id
    return image_id(provider.images[0])


# ---------------------------------------------------------------- Pillar 2 · topology

def test_waves_are_leaves_first():
    files, _ = storefront()
    waves = plan_waves(scan(files))
    assert [w["files"] for w in waves] == [["lib/money.php"], ["lib/db.php"], ["accounts.php", "orders.php", "refunds.php"], ["app.php"]]
    assert not any(w["cycle"] for w in waves)


def test_include_cycles_share_a_wave():
    files = {"a.php": "<?php require_once 'b.php';", "b.php": "<?php require_once 'a.php';", "c.php": "<?php require_once 'a.php';", "leaf.php": "<?php echo 1;"}
    waves = plan_waves(scan(files))
    assert waves[0] == {"wave": 0, "files": ["a.php", "b.php", "leaf.php"], "cycle": True}
    assert waves[1]["files"] == ["c.php"]


def test_staged_candidates_and_diagnosis():
    files, cfg = storefront()
    stages = staged_candidates(PROVIDERS["php5"], files, cfg, plan_waves(scan(files)))
    assert [s["stage"] for s in stages] == ["Runtime only", "Wave 0", "Wave 1", "Wave 2", "Wave 3"]
    assert stages[0]["candidate"] == files
    assert "count($lines)" in stages[1]["candidate"]["lib/money.php"] and stages[1]["candidate"]["app.php"] == files["app.php"]
    assert "runtime semantics" in diagnose([{"verdict": "divergent"}, {"verdict": "divergent"}])
    assert "Wave 2" in diagnose([{"stage": "Runtime only", "verdict": "matched", "files": []},
                                 {"stage": "Wave 2", "verdict": "divergent", "files": ["orders.php"]}])


def test_wave_strategy_rejects_browser_and_service_adapters(tmp_path):
    svc = Workbench(tmp_path)
    files, cfg = PROVIDERS["jquery"].specimen()
    project = svc.import_project("Checkout", files, provider="jquery", workflow=cfg)
    with pytest.raises(ValueError):
        svc.start(project["id"], "jquery", cfg, strategy="waves")
    with pytest.raises(ValueError):
        svc.start(project["id"], "jquery", cfg, strategy="sideways")


@live
def test_storefront_journey_verified_wave_by_wave(tmp_path):
    client = TestClient(create_app(tmp_path))
    project = client.post("/api/examples/storefront", headers=HEADERS).json()
    run = client.post("/api/runs", headers=HEADERS, json={"project": project["id"], "provider": "php5",
                                                         "workflow": project["workflow"], "strategy": "waves"}).json()["id"]
    client.app.state.workbench.pool.shutdown(wait=True)
    report = client.get("/api/runs/" + run).json()["report"]
    assert [w["stage"] for w in report["waves"]] == ["Runtime only", "Wave 0", "Wave 1", "Wave 2", "Wave 3"]
    assert report["waves"][0]["verdict"] == "divergent" and "runtime semantics" in report["wave_diagnosis"]
    retry = report["attempts"][0]["observations"][0]["steps"][3]["ledger"]
    assert len(report["baseline"][0]["steps"][3]["ledger"]) == 3 and len(retry) == 4
    assert [a["verdict"] for a in report["attempts"]] == ["divergent", "matched"]


# ---------------------------------------------------------------- Pillar 3 · model repair

def patch_answer(prompt):
    context = json.loads(prompt.split("Context JSON follows.\n", 1)[1])
    entry = next(s for s in context["sources"] if s["path"] == context["entry"])
    fixed = entry["candidate"].replace("$state == 0", "(float) $state == 0")
    return json.dumps({"rationale": "PHP 8 compares a non-numeric string with 0 as strings.", "files": [{"path": entry["path"], "source": fixed}]})


CONTEXT_ARGS = None


def repair_inputs():
    legacy = {"post.php": "<?php if ($state == 0) { echo 1; }"}
    cfg = {"entry": "post.php", "mode": "cli", "cases": [{"name": "c", "steps": [{"x": 1}]}]}
    base = [{"case": "c", "steps": [{"exit": 0, "output": 1, "stderr": ""}]}]
    seen = [{"case": "c", "steps": [{"exit": 0, "output": 2, "stderr": ""}]}]
    deltas = [{"path": "$[0].steps[0].output", "before": 1, "after": 2}]
    return legacy, dict(legacy), cfg, deltas, base, seen, [], PROVIDERS["php5"]


@pytest.mark.parametrize("provider", ["openai", "gemini", "ollama", "openai-compatible"])
def test_http_model_providers(monkeypatch, provider):
    def respond(method, path, body, headers):
        if provider == "gemini":
            text = patch_answer(body["contents"][0]["parts"][0]["text"])
            return 200, {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        prompt = body["messages"][-1]["content"]
        if provider == "ollama":
            return 200, {"message": {"content": patch_answer(prompt)}}
        return 200, {"choices": [{"message": {"content": patch_answer(prompt)}}]}

    fake = Fake(respond)
    try:
        for name in ("NECROPATCH_MODEL_PROVIDER", "NECROPATCH_MODEL", "NECROPATCH_MODEL_URL", "NECROPATCH_MODEL_KEY"):
            monkeypatch.delenv(name, raising=False)
        if provider != "openai-compatible":
            monkeypatch.setenv("NECROPATCH_MODEL_PROVIDER", provider)
        else:
            monkeypatch.setenv("NECROPATCH_MODEL", "local-coder")
        url = {"gemini": fake.url + "/v1beta/models/{model}:generateContent", "ollama": fake.url + "/api/chat"}.get(provider, fake.url + "/v1/chat/completions")
        monkeypatch.setenv("NECROPATCH_MODEL_URL", url)
        monkeypatch.setenv("NECROPATCH_MODEL_KEY", "test-key")
        s = repair_agents.settings()
        assert s.provider == provider
        files, rationale = repair_agents.repair(s, *repair_inputs())
        assert "(float) $state == 0" in files["post.php"] and "PHP 8" in rationale
        call = fake.calls[-1]
        if provider == "gemini":
            assert call["path"] == f"/v1beta/models/{s.model}:generateContent" and call["headers"]["x-goog-api-key"] == "test-key"
            assert call["body"]["generationConfig"]["responseMimeType"] == "application/json"
        elif provider == "ollama":
            assert call["body"]["format"] == "json" and call["body"]["stream"] is False
        else:
            assert call["headers"]["authorization"] == "Bearer test-key" and call["body"]["response_format"] == {"type": "json_object"}
        context = json.loads(call["body"]["messages"][-1]["content"].split("\n", 1)[1]) if provider != "gemini" else None
        if context:
            assert context["failing_steps"][0]["legacy"]["output"] == 1 and context["target_runtime"] == "PHP 8.4"
    finally:
        fake.close()


def anthropic_fake(stop_reason="end_turn"):
    def respond(method, path, body, headers):
        text = patch_answer(body["messages"][0]["content"]) if stop_reason == "end_turn" else ""
        return 200, {"id": "msg_test", "type": "message", "role": "assistant", "model": body["model"],
                     "content": [{"type": "text", "text": text}], "stop_reason": stop_reason, "stop_sequence": None,
                     "usage": {"input_tokens": 10, "output_tokens": 10}}
    return Fake(respond)


def test_claude_repair_through_the_official_sdk(monkeypatch):
    pytest.importorskip("anthropic")
    fake = anthropic_fake()
    try:
        monkeypatch.setenv("NECROPATCH_MODEL_PROVIDER", "anthropic")
        monkeypatch.delenv("NECROPATCH_MODEL", raising=False)
        monkeypatch.setenv("NECROPATCH_MODEL_URL", fake.url)
        monkeypatch.setenv("NECROPATCH_MODEL_KEY", "test-key")
        s = repair_agents.settings()
        assert s.model == "claude-opus-5-5"
        files, _ = repair_agents.repair(s, *repair_inputs())
        assert "(float) $state == 0" in files["post.php"]
        call = fake.calls[-1]
        # The SDK chooses how it presents the key (x-api-key or a bearer token); either way it must reach the API.
        assert call["path"].startswith("/v1/messages")
        assert "test-key" in (call["headers"].get("x-api-key"), call["headers"].get("authorization", "").removeprefix("Bearer "))
        assert "server-side-fallback-2026-07-01" in call["headers"]["anthropic-beta"]
        assert call["body"]["fallbacks"] == "default" and call["body"]["output_config"]["format"]["type"] == "json_schema"
        assert call["body"]["model"] == "claude-opus-5-5" and call["body"]["system"].startswith("You repair")
    finally:
        fake.close()


def test_model_answers_are_validated(monkeypatch):
    pytest.importorskip("anthropic")
    fake = anthropic_fake("refusal")
    try:
        s = repair_agents.Settings("anthropic", "claude-opus-5-5", fake.url, "test-key")
        with pytest.raises(Unavailable):
            repair_agents.repair(s, *repair_inputs())
    finally:
        fake.close()
    candidate = {"a.php": "<?php"}
    with pytest.raises(Unavailable):
        repair_agents.parse_patch(json.dumps({"rationale": "", "files": [{"path": "new.php", "source": "x"}]}), candidate)
    with pytest.raises(Unavailable):
        repair_agents.parse_patch("not json", candidate)
    # JSON-mode models (OpenRouter, Ollama) often map paths to sources; the same path checks apply.
    files, _ = repair_agents.parse_patch(json.dumps({"rationale": "r", "files": {"a.php": "<?php echo 1;"}}), candidate)
    assert files == {"a.php": "<?php echo 1;"}
    with pytest.raises(Unavailable):
        repair_agents.parse_patch(json.dumps({"rationale": "", "files": {"new.php": "x"}}), candidate)
    with pytest.raises(Unavailable):
        repair_agents.parse_patch(json.dumps({"rationale": "", "files": ["x"]}), candidate)
    with pytest.raises(ValueError):
        repair_agents.parse_patch(json.dumps({"rationale": "", "files": [{"path": "../a.php", "source": "x"}]}), candidate)
    monkeypatch.setenv("NECROPATCH_MODEL_PROVIDER", "unknown-cloud")
    with pytest.raises(ValueError):
        repair_agents.settings()


@live
def test_claude_repair_loop_verified_in_docker(tmp_path, monkeypatch):
    pytest.importorskip("anthropic")
    fake = anthropic_fake()
    try:
        monkeypatch.setenv("NECROPATCH_MODEL_PROVIDER", "anthropic")
        monkeypatch.setenv("NECROPATCH_MODEL_URL", fake.url)
        monkeypatch.setenv("NECROPATCH_MODEL_KEY", "test-key")
        source = ("<?php\n$input = json_decode(file_get_contents('php://stdin'), true);\n$db = new PDO('sqlite:ledger.db');\n"
                  "$db->exec('CREATE TABLE IF NOT EXISTS postings (invoice TEXT, cents INTEGER, state TEXT)');\n"
                  "$find = $db->prepare('SELECT state FROM postings WHERE invoice = ?');\n$find->execute(array($input['invoice']));\n"
                  "$state = $find->fetchColumn();\nif ($state !== false && $state == 0) { echo json_encode(array('ok' => true)); exit; }\n"
                  "$db->prepare('INSERT INTO postings VALUES (?, ?, ?)')->execute(array($input['invoice'], $input['cents'], 'posted'));\n"
                  "echo json_encode(array('ok' => true));\n")
        svc = Workbench(tmp_path)
        project = svc.import_project("Reversed comparison", {"post.php": source})
        cfg = {"entry": "post.php", "mode": "cli", "database": "ledger.db", "table": "postings",
               "cases": [{"name": "Retry", "steps": [{"invoice": "A", "cents": 5}, {"invoice": "A", "cents": 5}]}]}
        assert svc.providers["php5"].repair(svc.providers["php5"].migrate(project["files"], cfg), cfg, []) is None
        run = svc.start(project["id"], "php5", cfg, allow_model=True)
        svc.pool.shutdown(wait=True)
        report = svc.run(run)["report"]
        assert [(a["origin"], a["verdict"]) for a in report["attempts"]] == [("migration", "divergent"), ("model", "matched")], report.get("repair_error") or report.get("error")
        assert report["attempts"][-1]["model_provider"] == "anthropic" and report["attempts"][-1]["model"] == "claude-opus-5-5"
    finally:
        fake.close()


# ---------------------------------------------------------------- Pillar 4 · GitHub pull request

SHA = "a" * 40


def finished_run(verdict="matched"):
    ledger = lambda n: [{"invoice": {"storage": "text", "value": "N-001"}, "cents": {"storage": "integer", "value": "1250"}}] * n
    obs = lambda n: [{"case": "Invoice retry", "steps": [{"exit": 0, "output": {"ok": True}, "stderr": "", "ledger": ledger(1)},
                                                          {"exit": 0, "output": {"ok": True}, "stderr": "", "ledger": ledger(n)}]}]
    attempts = [
        {"number": 1, "origin": "migration", "verdict": "divergent", "digest": "1" * 64, "observations": obs(2),
         "candidate": {"invoice.php": "<?php count($x); 0 == $p;"}, "patch": "-sizeof\n+count", "cases": [{"name": "Invoice retry", "steps": 2, "verdict": "divergent"}]},
        {"number": 2, "origin": "recipe", "verdict": verdict, "digest": "2" * 64, "observations": obs(1),
         "candidate": {"invoice.php": "<?php count($x); 0 == (float) $p;"}, "patch": "-0 == $p\n+0 == (float) $p",
         "cases": [{"name": "Invoice retry", "steps": 2, "verdict": verdict}]}]
    report = {"provider": "php5", "verdict": verdict, "policy": "exact-json-v1", "baseline": obs(1), "attempts": attempts}
    return {"id": "f" * 32, "project": "p", "status": "complete", "report": report, "reviews": []}


def github_project():
    return {"name": "octo/legacy-shop", "origin": "github@" + SHA, "files": {"invoice.php": "<?php sizeof($x); 0 == $p;", "README.md": "x"},
            "analysis": {"advisories": {"status": "checked", "findings": [
                {"id": "GHSA-xxxx", "url": "https://osv.dev/vulnerability/GHSA-xxxx", "cves": ["CVE-2020-11022"], "name": "jquery", "version": "1.12.4"}]}}}


def github_fake():
    def respond(method, path, body, headers):
        assert headers["authorization"] == "Bearer gh-test"
        if method == "GET" and path == "/repos/octo/legacy-shop":
            return 200, {"default_branch": "main"}
        if path == f"/repos/octo/legacy-shop/git/commits/{SHA}":
            return 200, {"sha": SHA, "tree": {"sha": "tree0"}}
        if path.endswith("/git/blobs"):
            return 201, {"sha": "blob1"}
        if path.endswith("/git/trees"):
            return 201, {"sha": "tree1"}
        if path.endswith("/git/commits"):
            return 201, {"sha": "c" * 40}
        if path.endswith("/git/refs"):
            return 201, {"ref": body["ref"]}
        if path.endswith("/pulls"):
            return 201, {"number": 7, "html_url": "https://github.com/octo/legacy-shop/pull/7"}
        if path.endswith("/issues/7/comments"):
            return 201, {"html_url": "https://github.com/octo/legacy-shop/pull/7#issuecomment-1"}
        return 404, {"message": "unexpected " + path}
    return Fake(respond)


def test_autopsy_report_contents():
    text = autopsy(finished_run(), github_project())
    assert "behavioral_parity-100%25%20of%201%20recorded%20cases-brightgreen" in text
    assert "Regression caught: Invoice retry, step 2" in text
    assert text.count("| N-001 | 1250 |") == 1 + 2 + 1  # legacy, broken attempt (2 rows), delivered candidate
    assert "CVE-2020-11022" in text and "separate upgrade" in text and "```diff" in text
    assert "not_established" in autopsy(finished_run("divergent"), github_project())


def test_pull_request_flow_against_github_api():
    fake = github_fake()
    try:
        record = open_pull_request(finished_run(), github_project(), token="gh-test", api=fake.url)
    finally:
        fake.close()
    sequence = [(c["method"], re.sub(r"[0-9a-f]{40}", "<sha>", c["path"])) for c in fake.calls]
    assert sequence == [("GET", "/repos/octo/legacy-shop"), ("GET", "/repos/octo/legacy-shop/git/commits/<sha>"),
                        ("POST", "/repos/octo/legacy-shop/git/blobs"), ("POST", "/repos/octo/legacy-shop/git/trees"),
                        ("POST", "/repos/octo/legacy-shop/git/commits"), ("POST", "/repos/octo/legacy-shop/git/refs"),
                        ("POST", "/repos/octo/legacy-shop/pulls"), ("POST", "/repos/octo/legacy-shop/issues/7/comments")]
    bodies = {c["path"].rsplit("/", 1)[-1]: c["body"] for c in fake.calls if c["body"]}
    assert bodies["blobs"]["content"] == "<?php count($x); 0 == (float) $p;"
    assert bodies["trees"] == {"base_tree": "tree0", "tree": [{"path": "invoice.php", "mode": "100644", "type": "blob", "sha": "blob1"},
                                                              {"path": "README.md", "mode": "100644", "type": "blob", "sha": None}]}
    assert bodies["commits"]["parents"] == [SHA] and bodies["refs"]["ref"] == "refs/heads/necropatch/ffffffffffff"
    assert bodies["pulls"]["head"] == "necropatch/ffffffffffff" and bodies["pulls"]["base"] == "main"
    assert "Regression caught" in bodies["comments"]["body"]
    assert record["number"] == 7 and record["branch"] == "necropatch/ffffffffffff"


def test_pull_request_guards():
    with pytest.raises(ValueError, match="matched"):
        open_pull_request(finished_run("divergent"), github_project(), token="gh-test", api="http://127.0.0.1:9")
    with pytest.raises(ValueError, match="pinned GitHub"):
        open_pull_request(finished_run(), {**github_project(), "origin": "folder"}, token="gh-test", api="http://127.0.0.1:9")
    with pytest.raises(ValueError, match="NECROPATCH_GITHUB_TOKEN"):
        open_pull_request(finished_run(), github_project(), token=None)


def test_pull_request_endpoint_records_delivery(tmp_path, monkeypatch):
    fake = github_fake()
    try:
        monkeypatch.setenv("NECROPATCH_GITHUB_TOKEN", "gh-test")
        monkeypatch.setenv("NECROPATCH_GITHUB_API", fake.url)
        client = TestClient(create_app(tmp_path))
        svc = client.app.state.workbench
        project = svc.import_project("octo/legacy-shop", github_project()["files"], "github@" + SHA)
        run = finished_run()
        with svc.db() as c:
            c.execute("INSERT INTO runs VALUES (?,?,?,?,?)", (run["id"], project["id"], time.time(), "complete", json.dumps(run["report"])))
        assert client.get("/api/capabilities").json()["github_pull_requests"] is True
        record = client.post(f"/api/runs/{run['id']}/pull-request", headers=HEADERS).json()
        assert record["url"].endswith("/pull/7")
        assert client.get("/api/runs/" + run["id"]).json()["report"]["pull_request"]["number"] == 7
        assert client.post(f"/api/runs/{run['id']}/pull-request", headers=HEADERS).status_code == 400
    finally:
        fake.close()


# ---------------------------------------------------------------- Pillar 5 · shadow traffic

def origin(divergent_every=0, fail=False):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _reply(self):
            length = int(self.headers.get("content-length") or 0)
            if length:
                self.rfile.read(length)
            n = int(self.path.rsplit("/", 1)[-1])
            half = n / 2 if divergent_every and n % divergent_every == 0 and n % 2 else n // 2
            data = json.dumps({"n": n, "half": half}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = _reply

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    if not fail:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    else:
        server.server_close()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def drive(proxy, count, method="GET"):
    port, local, wrong = proxy.server.server_address[1], threading.local(), []

    def hit(i):
        conn = getattr(local, "conn", None) or http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        local.conn = conn
        conn.request(method, f"/half/{i}", body=b"{}" if method == "POST" else None, headers={"Content-Type": "application/json"})
        body = json.loads(conn.getresponse().read())
        if body["half"] != i // 2:
            wrong.append(i)

    with ThreadPoolExecutor(16) as pool:
        list(pool.map(hit, range(count)))
    proxy.drain()
    return wrong


def test_shadow_cutover_after_10000_identical_requests():
    (legacy, legacy_url), (candidate, candidate_url) = origin(), origin()
    proxy = ShadowProxy(legacy_url, candidate_url).start()
    try:
        assert drive(proxy, 10000) == []
        report = proxy.report()
        assert report["compared"] == 10000 and report["diverged"] == 0 and report["parity_percent"] == 100.0
        assert report["cutover_ready"] is True
        conn = http.client.HTTPConnection("127.0.0.1", proxy.server.server_address[1])
        conn.request("GET", "/__necropatch/shadow-report")
        assert json.loads(conn.getresponse().read())["cutover_ready"] is True
    finally:
        proxy.stop(); legacy.shutdown(); candidate.shutdown()


def test_shadow_detects_divergence_and_keeps_serving_legacy(tmp_path):
    (legacy, legacy_url), (candidate, candidate_url) = origin(), origin(divergent_every=1)
    log = tmp_path / "divergences.jsonl"
    proxy = ShadowProxy(legacy_url, candidate_url, log_path=str(log), min_requests=100).start()
    try:
        assert drive(proxy, 1000) == []  # clients only ever see legacy answers
        report = proxy.report()
        assert report["diverged"] == 500 and report["matched"] == 500 and report["cutover_ready"] is False
        lines = log.read_text(encoding="utf8").splitlines()
        assert len(lines) == 500 and json.loads(lines[0])["differences"][0]["field"] == "body"
        assert drive(proxy, 50, "POST") == []
        assert proxy.report()["not_mirrored"] == 50
    finally:
        proxy.stop(); legacy.shutdown(); candidate.shutdown()


def test_shadow_counts_candidate_failures_and_mirrors_writes_on_request():
    (legacy, legacy_url), (_, dead_url) = origin(), origin(fail=True)
    proxy = ShadowProxy(legacy_url, dead_url, mirror_writes=True, min_requests=1).start()
    try:
        assert drive(proxy, 20, "POST") == []
        report = proxy.report()
        assert report["mirrored"] == 20 and report["candidate_errors"] == 20 and report["cutover_ready"] is False
    finally:
        proxy.stop(); legacy.shutdown()
    assert not cutover_ready({"compared": 9999, "diverged": 0, "candidate_errors": 0})


def test_shadow_kit_is_exported(tmp_path, monkeypatch):
    files = kit({"provider": "php5", "verdict": "matched", "attempts": [{"number": 2}]})
    assert set(files) == {"necropatch_shadow.py", "nginx.conf", "README.md"}
    assert "upstream app" in files["nginx.conf"] and "attempts/2/" in files["README.md"]
    compile(files["necropatch_shadow.py"], "necropatch_shadow.py", "exec")
    import necropatch.service as engine
    monkeypatch.setattr(engine, "image_id", lambda tag: (_ for _ in ()).throw(Unavailable("offline")))
    client = TestClient(create_app(tmp_path))
    project = client.post("/api/specimens/php5", headers=HEADERS).json()
    run = client.post("/api/runs", headers=HEADERS, json={"project": project["id"], "provider": "php5", "workflow": project["workflow"]}).json()["id"]
    client.app.state.workbench.pool.shutdown(wait=True)
    names = zipfile.ZipFile(io.BytesIO(client.get(f"/api/runs/{run}/export").content)).namelist()
    assert {"shadow/necropatch_shadow.py", "shadow/nginx.conf", "necropatch/topology.py", "necropatch/public.py"} <= set(names)
    help_text = subprocess.run([sys.executable, "-m", "necropatch", "shadow", "--help"], capture_output=True, text=True, cwd=ROOT, timeout=60).stdout
    assert "--mirror-writes" in help_text


# ---------------------------------------------------------------- Pillar 6 · public instance

def test_rate_limiter_window():
    now = [0.0]
    limiter = RateLimiter(window=60, clock=lambda: now[0])
    assert [limiter.allow("1.2.3.4", "runs", 2)[0] for _ in range(3)] == [True, True, False]
    assert limiter.allow("5.6.7.8", "runs", 2)[0] is True
    now[0] = 61
    assert limiter.allow("1.2.3.4", "runs", 2) == (True, 0)


def test_public_mode_api(tmp_path, monkeypatch):
    monkeypatch.delenv("NECROPATCH_GITHUB_TOKEN", raising=False)
    settings = PublicSettings(enabled=True, hosts=["necropatch.example.org", "testserver"], runs_per_hour=1, imports_per_hour=2,
                              allow_model=False, allow_pull_requests=False)
    client = TestClient(create_app(tmp_path, public=settings))
    assert client.post("/api/projects", headers=HEADERS, json={"files": {"a.py": "x"}}).status_code == 403
    assert client.post("/api/import/archive", headers=HEADERS, content=b"PK").status_code == 403
    project = client.post("/api/specimens/php5", headers=HEADERS).json()
    assert client.post("/api/specimens/php5", headers=HEADERS).status_code == 200
    limited = client.post("/api/specimens/php5", headers=HEADERS)
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0
    body = {"project": project["id"], "provider": "php5", "workflow": project["workflow"], "allow_model": True}
    assert client.post("/api/runs", headers=HEADERS, json=body).status_code == 403
    caps = client.get("/api/capabilities").json()
    assert caps["public"] is True and caps["uploads"] is False and caps["github_pull_requests"] is False
    health = client.get("/api/health").json()
    assert {"status", "docker", "docker_runtime", "public", "active_runs"} <= set(health) and health["public"] is True
    assert TestClient(create_app(tmp_path / "b", public=settings), base_url="http://evil.example").get("/api/providers").status_code == 400
    assert TestClient(create_app(tmp_path / "c", public=settings), base_url="http://necropatch.example.org").get("/api/providers").status_code == 200


def test_docker_runtime_isolation_flag(monkeypatch):
    import necropatch.runtime as runtime
    captured = {}

    class Stop(Exception):
        pass

    def fake_popen(cmd, **kwargs):
        captured["cmd"] = cmd
        raise Stop()

    monkeypatch.setattr(runtime.subprocess, "Popen", fake_popen)
    monkeypatch.setenv("NECROPATCH_DOCKER_RUNTIME", "runsc")
    with pytest.raises(Stop):
        runtime.execute("img", "true", "script.py", {"a.py": ""}, {"cases": []}, Event())
    cmd = captured["cmd"]
    assert cmd[cmd.index("--runtime") + 1] == "runsc" and cmd.index("--runtime") < cmd.index("img")
    assert "--network" in cmd and cmd[cmd.index("--network") + 1] == "none"
    monkeypatch.setenv("NECROPATCH_DOCKER_RUNTIME", "runsc; rm -rf /")
    with pytest.raises(ValueError):
        runtime.execute("img", "true", "script.py", {"a.py": ""}, {"cases": []}, Event())
    monkeypatch.delenv("NECROPATCH_DOCKER_RUNTIME")
    with pytest.raises(Stop):
        runtime.execute("img", "true", "script.py", {"a.py": ""}, {"cases": []}, Event())
    assert "--runtime" not in captured["cmd"]


def test_public_bind_guard_and_deploy_files():
    env = {k: v for k, v in os.environ.items() if k != "NECROPATCH_PUBLIC"}
    refused = subprocess.run([sys.executable, "-m", "necropatch", "serve", "--host", "0.0.0.0", "--port", "1"],
                             capture_output=True, text=True, cwd=ROOT, env=env, timeout=60)
    assert refused.returncode != 0 and "NECROPATCH_PUBLIC=1" in refused.stderr
    dockerfile = (ROOT / "deploy" / "Dockerfile").read_text(encoding="utf8")
    compose = (ROOT / "deploy" / "compose.yaml").read_text(encoding="utf8")
    assert '"--host", "0.0.0.0"' in dockerfile and "NECROPATCH_PUBLIC=1" in dockerfile and "/api/health" in dockerfile
    assert "NECROPATCH_DOCKER_RUNTIME" in compose and "runsc" in compose and "kata-fc" in compose
