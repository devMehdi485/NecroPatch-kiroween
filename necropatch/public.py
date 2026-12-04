"""Settings for a hosted, multi-visitor NecroPatch instance.

``NECROPATCH_PUBLIC=1`` switches the API into public mode:

* only public GitHub revisions and bundled specimens can be imported (no folder or
  ZIP uploads, so nobody's private code lands in the shared gallery);
* comparison starts and imports are rate-limited per client address;
* model repair and pull-request delivery are disabled unless explicitly re-enabled;
* ``NECROPATCH_ALLOWED_HOSTS`` lists the public host names the server answers to.

``NECROPATCH_DOCKER_RUNTIME`` selects the OCI runtime for every worker container,
for example ``runsc`` (gVisor) or ``kata-fc`` (Kata Containers on Firecracker micro-VMs).
"""
import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field

LOCAL_HOSTS = ["localhost", "127.0.0.1", "[::1]", "testserver"]


def docker_runtime():
    value = os.getenv("NECROPATCH_DOCKER_RUNTIME", "").strip()
    if value and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value):
        raise ValueError("Invalid NECROPATCH_DOCKER_RUNTIME")
    return value or None


@dataclass
class PublicSettings:
    enabled: bool = False
    hosts: list = field(default_factory=lambda: list(LOCAL_HOSTS))
    runs_per_hour: int = 12
    imports_per_hour: int = 30
    allow_model: bool = False
    allow_pull_requests: bool = False
    trust_proxy: bool = False

    @classmethod
    def from_env(cls):
        enabled = os.getenv("NECROPATCH_PUBLIC") == "1"
        hosts = list(LOCAL_HOSTS)
        hosts += [h.strip() for h in os.getenv("NECROPATCH_ALLOWED_HOSTS", "").split(",") if h.strip()]
        return cls(enabled=enabled, hosts=hosts,
                   runs_per_hour=int(os.getenv("NECROPATCH_RUNS_PER_HOUR", "12")),
                   imports_per_hour=int(os.getenv("NECROPATCH_IMPORTS_PER_HOUR", "30")),
                   allow_model=not enabled or os.getenv("NECROPATCH_PUBLIC_MODEL") == "1",
                   allow_pull_requests=not enabled or os.getenv("NECROPATCH_PUBLIC_PULL_REQUESTS") == "1",
                   trust_proxy=os.getenv("NECROPATCH_TRUST_PROXY") == "1")


class RateLimiter:
    """Sliding one-hour window per (client, bucket)."""

    def __init__(self, window=3600.0, clock=time.monotonic):
        self.window, self.clock, self.lock, self.hits = window, clock, threading.Lock(), {}

    def allow(self, client, bucket, limit):
        now = self.clock()
        with self.lock:
            queue = self.hits.setdefault((client, bucket), deque())
            while queue and now - queue[0] >= self.window:
                queue.popleft()
            if len(queue) >= limit:
                return False, int(self.window - (now - queue[0])) + 1
            queue.append(now)
            return True, 0


def client_address(request, trust_proxy):
    if trust_proxy and request.headers.get("x-forwarded-for"):
        return request.headers["x-forwarded-for"].split(",")[0].strip()
    return request.client.host if request.client else "unknown"
