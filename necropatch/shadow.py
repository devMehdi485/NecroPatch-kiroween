"""Strangler-fig shadow proxy: legacy answers, the candidate runs silently, every response is compared.

Standalone on purpose (standard library only): NecroPatch copies this file
verbatim into each exported bundle as ``shadow/necropatch_shadow.py``.

Clients always receive the legacy response. Each mirrored request is replayed
asynchronously against the candidate; status, selected headers and the body
(canonical JSON when both sides are JSON) are compared. Only safe methods are
mirrored unless ``--mirror-writes`` is given, because a mirrored write repeats
its side effects: use it only when the candidate owns an isolated datastore.
``GET /__necropatch/shadow-report`` returns live parity counters; the proxy
reports ``cutover_ready`` once enough requests compared with zero divergence.
"""
import argparse
import http.client
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

SAFE = {"GET", "HEAD", "OPTIONS"}
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "content-length", "host"}
REPORT_PATH = "/__necropatch/shadow-report"


class Upstream:
    """One keep-alive connection per thread to an HTTP origin."""

    def __init__(self, url, timeout=10):
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("Upstream must be an http(s) URL: " + url)
        self.scheme, self.host, self.timeout = parts.scheme, parts.hostname, timeout
        self.port = parts.port or (443 if parts.scheme == "https" else 80)
        self.local = threading.local()

    def _connection(self, fresh=False):
        if fresh or getattr(self.local, "conn", None) is None:
            cls = http.client.HTTPSConnection if self.scheme == "https" else http.client.HTTPConnection
            self.local.conn = cls(self.host, self.port, timeout=self.timeout)
        return self.local.conn

    def request(self, method, path, headers, body):
        for attempt in (0, 1):
            conn = self._connection(fresh=attempt == 1)
            try:
                conn.request(method, path, body=body, headers=headers)
                response = conn.getresponse()
                return response.status, {k.lower(): v for k, v in response.getheaders()}, response.read()
            except (http.client.HTTPException, OSError):
                conn.close()
                self.local.conn = None
                if attempt:
                    raise


def canonical(headers, body):
    if "json" in headers.get("content-type", ""):
        try:
            return json.dumps(json.loads(body), sort_keys=True, separators=(",", ":"))
        except ValueError:
            pass
    return body.decode("utf-8", "replace")


class Stats:
    def __init__(self, log_path=None, keep=100):
        self.lock, self.keep, self.log_path = threading.Lock(), keep, log_path
        self.counts = dict(received=0, mirrored=0, compared=0, matched=0, diverged=0, candidate_errors=0, not_mirrored=0)
        self.divergences, self.started = [], time.time()

    def add(self, key, record=None):
        with self.lock:
            self.counts[key] += 1
            if record is not None:
                if len(self.divergences) < self.keep:
                    self.divergences.append(record)
                if self.log_path:
                    with open(self.log_path, "a", encoding="utf8") as log:
                        log.write(json.dumps(record) + "\n")

    def snapshot(self, min_requests):
        with self.lock:
            c = dict(self.counts)
            examples = list(self.divergences[:10])
        parity = 100.0 * c["matched"] / c["compared"] if c["compared"] else None
        return {**c, "parity_percent": parity, "min_requests": min_requests,
                "cutover_ready": cutover_ready(c, min_requests), "uptime_seconds": round(time.time() - self.started, 1),
                "examples": examples}


def cutover_ready(counts, min_requests=10000):
    """Ready only after enough compared requests with no divergence and no candidate failure."""
    return counts["compared"] >= min_requests and counts["diverged"] == 0 and counts["candidate_errors"] == 0


class ShadowProxy:
    def __init__(self, legacy, candidate, host="127.0.0.1", port=0, mirror_writes=False, log_path=None,
                 min_requests=10000, workers=8, compare_headers=("content-type",)):
        self.legacy, self.candidate = Upstream(legacy), Upstream(candidate)
        self.mirror_writes, self.min_requests = mirror_writes, min_requests
        self.compare_headers = tuple(h.lower() for h in compare_headers)
        self.stats, self.pool = Stats(log_path), ThreadPoolExecutor(max_workers=workers, thread_name_prefix="shadow")
        self.pending, self.idle = 0, threading.Condition()
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _handle(self):
                length = int(self.headers.get("content-length") or 0)
                body = self.rfile.read(length) if length else None
                if self.path == REPORT_PATH and self.command == "GET":
                    return self._send(200, {"content-type": "application/json"},
                                      json.dumps(proxy.stats.snapshot(proxy.min_requests)).encode())
                proxy.stats.add("received")
                headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
                try:
                    status, response_headers, payload = proxy.legacy.request(self.command, self.path, headers, body)
                except OSError as e:
                    return self._send(502, {"content-type": "text/plain"}, ("Legacy origin unavailable: " + str(e)).encode())
                # Queue the mirror before answering, so a client that has its answer can rely on drain().
                if self.command in SAFE or proxy.mirror_writes:
                    proxy.stats.add("mirrored")
                    proxy.mirror(self.command, self.path, headers, body, (status, response_headers, payload))
                else:
                    proxy.stats.add("not_mirrored")
                self._send(status, response_headers, payload)

            def _send(self, status, headers, payload):
                self.send_response(status)
                for key, value in headers.items():
                    if key.lower() not in HOP:
                        self.send_header(key, value)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(payload)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _handle

        self.server = ThreadingHTTPServer((host, port), Handler)
        self.server.daemon_threads = True
        self.thread = None

    @property
    def url(self):
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    def compare(self, method, path, headers, body, legacy):
        status, legacy_headers, payload = legacy
        try:
            c_status, c_headers, c_payload = self.candidate.request(method, path, headers, body)
        except OSError as e:
            return self.stats.add("candidate_errors", {"method": method, "path": path, "error": str(e)[:300]})
        differences = []
        if status != c_status:
            differences.append({"field": "status", "legacy": status, "candidate": c_status})
        for name in self.compare_headers:
            if legacy_headers.get(name) != c_headers.get(name):
                differences.append({"field": "header:" + name, "legacy": legacy_headers.get(name), "candidate": c_headers.get(name)})
        a, b = canonical(legacy_headers, payload), canonical(c_headers, c_payload)
        if a != b:
            differences.append({"field": "body", "legacy": a[:500], "candidate": b[:500]})
        self.stats.add("compared")
        if differences:
            self.stats.add("diverged", {"method": method, "path": path, "differences": differences, "at": time.time()})
        else:
            self.stats.add("matched")

    def start(self):
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def mirror(self, *args):
        with self.idle:
            self.pending += 1
        try:
            self.pool.submit(self._compare_and_release, *args)
        except RuntimeError:  # the proxy is stopping: the client was still served by legacy
            self._release()

    def _compare_and_release(self, *args):
        try:
            self.compare(*args)
        finally:
            self._release()

    def _release(self):
        with self.idle:
            self.pending -= 1
            if not self.pending:
                self.idle.notify_all()

    def drain(self, timeout=None):
        """Wait until every mirrored request has been compared. Returns False on timeout."""
        with self.idle:
            return self.idle.wait_for(lambda: self.pending == 0, timeout)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.pool.shutdown(wait=True)

    def report(self):
        return self.stats.snapshot(self.min_requests)


def nginx_conf(shadow="127.0.0.1:9000", candidate="127.0.0.1:8081", server_name="_"):
    return f"""# Edge configuration generated by NecroPatch.
# Phase 1 (shadow): every request goes through the shadow proxy, which answers from legacy
# and replays safe requests against the candidate. Phase 2 (cutover): once
# {REPORT_PATH} reports cutover_ready, point `upstream app` at the candidate.
upstream app {{
    server {shadow};      # phase 1: NecroPatch shadow proxy
    # server {candidate}; # phase 2: migrated service after cutover
    keepalive 32;
}}
server {{
    listen 80;
    server_name {server_name};
    location = {REPORT_PATH} {{
        allow 127.0.0.1;
        deny all;
        proxy_pass http://app;
    }}
    location / {{
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_pass http://app;
    }}
}}
"""


def kit(report):
    """Files written to shadow/ in an exported bundle."""
    attempts = report.get("attempts") or []
    final = attempts[-1]["number"] if attempts else "N"
    verdict = report.get("verdict", "insufficient evidence")
    readme = f"""# Shadow deployment kit

Verdict of the sandbox comparison: **{verdict}** (provider `{report.get('provider')}`, final candidate `attempts/{final}/`).
The sandbox proves parity on the recorded fixtures only. Shadow traffic extends the evidence to real requests before cutover.

1. Serve the legacy application on `127.0.0.1:8080` and the candidate from `attempts/{final}/` on `127.0.0.1:8081`.
   The candidate must use its own copy of any database.
2. Start the comparator:
   `python necropatch_shadow.py --legacy http://127.0.0.1:8080 --candidate http://127.0.0.1:8081 --port 9000 --log divergences.jsonl --min-requests 10000`
3. Put `nginx.conf` in front (or point your load balancer at port 9000). Clients keep receiving legacy responses.
4. Watch `GET {REPORT_PATH}` (loopback only). `cutover_ready` becomes true after 10,000 compared requests
   with zero divergence and zero candidate errors. Each divergence is appended to `divergences.jsonl`.
5. Cut over by switching the nginx upstream to the candidate. Keep the legacy service available for rollback.

Writes (POST, PUT, PATCH, DELETE) are not mirrored by default because replaying them repeats side effects.
Add `--mirror-writes` only when the candidate's datastore is isolated from production.
"""
    return {"necropatch_shadow.py": Path(__file__).read_text(encoding="utf8"),
            "nginx.conf": nginx_conf(), "README.md": readme}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="necropatch shadow", description="Shadow-traffic comparator for a strangler-fig cutover")
    ap.add_argument("--legacy", required=True)
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9000)
    ap.add_argument("--log")
    ap.add_argument("--min-requests", type=int, default=10000)
    ap.add_argument("--mirror-writes", action="store_true")
    args = ap.parse_args(argv)
    proxy = ShadowProxy(args.legacy, args.candidate, args.host, args.port, args.mirror_writes, args.log, args.min_requests)
    print(f"Shadow proxy on {proxy.url} · report at {proxy.url}{REPORT_PATH}", flush=True)
    try:
        proxy.server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        proxy.stop()


if __name__ == "__main__":
    main()
