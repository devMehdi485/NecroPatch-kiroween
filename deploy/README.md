# Hosting a public NecroPatch instance

This folder turns the local workbench into a hosted instance that visitors open in a browser. It is
tested locally (public-mode API tests, `docker compose config`); it is **not** deployed by this repository.
A domain, a VM and a TLS certificate belong to whoever operates the instance.

## What public mode changes

`NECROPATCH_PUBLIC=1` (set by the image) makes the API:

- accept imports of **public GitHub revisions** and bundled specimens only; folder and ZIP uploads return 403;
- rate-limit comparisons (`NECROPATCH_RUNS_PER_HOUR`, default 12) and imports (`NECROPATCH_IMPORTS_PER_HOUR`, default 30) per client;
- disable model repair and pull-request delivery unless `NECROPATCH_PUBLIC_MODEL=1` / `NECROPATCH_PUBLIC_PULL_REQUESTS=1`;
- answer only the host names listed in `NECROPATCH_ALLOWED_HOSTS`, and keep the `X-Necropatch` write header.

Every comparison still runs in a disposable container with no network, a read-only root, dropped
capabilities, an unprivileged user and CPU/memory/PID limits. `NECROPATCH_DOCKER_RUNTIME` adds a
second isolation layer: `runsc` (gVisor, user-space kernel) or `kata-fc` (Kata Containers on Firecracker micro-VMs).

## Steps

1. Provision a dedicated Linux VM (4 vCPU, 8 GB RAM is comfortable) with Docker Engine.
2. Install gVisor and register it with Docker (`runsc install`, then restart Docker), or install Kata Containers with the Firecracker hypervisor.
3. Prepare the worker images on the VM, exactly as in the main README (`docker pull ...`, `docker build workers/browser`, `docker build workers/fastapi`).
4. Point a DNS record at the VM, then from the repository root:

   ```sh
   NECROPATCH_DOMAIN=necropatch.example.org docker compose -f deploy/compose.yaml up -d --build
   ```

5. Check `https://necropatch.example.org/api/health`: `docker` must be `true` and `docker_runtime` must show the runtime you chose.

## Limits

- **Single node.** State lives in one SQLite file on one VM. This is not a high-availability deployment;
  it would need a shared database, a work queue and several worker hosts.
- **Shared gallery.** All visitors see the same projects and runs. Public mode therefore refuses uploads; do not enable them on a shared instance.
- **Docker socket.** The control plane drives the host engine. Treat the VM as dedicated to NecroPatch.
- **Cold timing.** A specimen comparison takes a few seconds per runtime on warm images; first runs after an image pull are slower.
