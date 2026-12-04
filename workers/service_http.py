"""Observe a generated service through real HTTP inside a network-isolated worker."""
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8080"
ROOT = Path.cwd()
fixture = json.loads(Path("../fixture.json").read_text())

def post(payload):
    req = Request(BASE + "/execute", data=json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(req, timeout=12) as reply:
        if reply.status != 200 or reply.headers.get_content_type() != "application/json":
            raise ValueError("Invalid service response")
        return json.load(reply)

def contract(server):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("Generated service failed to start")
        try:
            with urlopen(BASE + "/openapi.json", timeout=1) as stream:
                schema = json.load(stream)
            break
        except URLError:
            time.sleep(.1)
    else:
        raise TimeoutError("OpenAPI endpoint did not start")
    operation = schema["paths"]["/execute"]["post"]
    models = schema["components"]["schemas"]
    for spec, required in [(operation["requestBody"], {"payload"}),
                           (operation["responses"]["200"], {"output", "exit", "stderr"})]:
        ref = spec["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
        if not required.issubset(models[ref]["required"]):
            raise ValueError("OpenAPI schema lacks required workflow fields")
    try:
        post({})
    except HTTPError as exc:
        if exc.code == 422:
            return
        raise
    raise ValueError("Service accepted a request without a payload")

def ledger(db):
    table = '"' + fixture['table'] + '"'
    columns = [c[1] for c in db.execute("PRAGMA table_info(" + table + ")")]
    if not columns:
        raise ValueError("Missing ledger table")
    if fixture["ledger_observer"] == "script.php":
        pairs = []
        for name in columns:
            q = '"' + name.replace('"', '""') + '"'
            pairs.extend(["typeof("+q+")", "hex(CAST("+q+" AS BLOB))"])
        rows = []
        for row in db.execute("SELECT "+",".join(pairs)+" FROM "+table):
            record = {}
            for i, col in enumerate(columns):
                typ, value = row[2*i:2*i+2]
                record[col] = {"storage":typ, "value":None if typ=="null" else value if typ=="blob" else bytes.fromhex(value).decode()}
            rows.append(record)
        return sorted(rows, key=lambda r: json.dumps(r, separators=(",", ":")))
    return sorted([list(row) for row in db.execute("SELECT * FROM "+table)],key=json.dumps)

def observe(case):
    with tempfile.TemporaryDirectory() as folder:
        repo = Path(folder) / "src"
        shutil.copytree(ROOT, repo)
        if fixture.get("seed_sql"):
            with sqlite3.connect(repo / fixture["database"]) as db:
                db.executescript(fixture["seed_sql"])
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "necropatch_gateway:app",
                                   "--host","127.0.0.1","--port","8080"],cwd=repo,
                                  stdout=subprocess.DEVNULL, stderr=sys.stderr)
        try:
            contract(server)
            steps = []
            for step in case["steps"]:
                observation = post({"payload": step})
                if fixture.get("table"):
                    with sqlite3.connect(repo / fixture["database"]) as db:
                        observation["ledger"] = ledger(db)
                steps.append(observation)
            return {"case":case["name"], "steps":steps}
        finally:
            server.terminate()
            server.wait(timeout=5)

print(json.dumps([observe(case) for case in fixture["cases"]]))
