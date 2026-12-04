# NecroPatch

A local migration workbench for inspecting repositories and testing whether a specific workflow changes during a migration. The browser, CLI and Kiro MCP tools use the same projects and evidence history.

**What it catches, in one example.** A PHP 5.6 invoice script is migrated to PHP 8.4. Replaying the same invoice twice returns an identical receipt on both runtimes, but the idempotency guard relies on `0 == "posted"`, which is true in PHP 5 and false in PHP 8, so the guard no longer fires and the retry writes a second 1,250-cent row to SQLite. NecroPatch runs both versions in offline Docker containers, records the receipt *and* the committed ledger after every step, flags the extra row, applies a targeted repair, re-runs the same fixture and exports the evidence with SHA-256 digests and a standalone replay script.

## Three-minute judge path

After the launch steps below, open <http://127.0.0.1:8765>:

1. Click **Run Full Demo (3 Specimens)** in the header. Invoice (PHP 5.6 → 8.4), Allocation (Python 2.7 → 3.13) and Checkout (jQuery → TypeScript) run in parallel; each card shows its verdict and an **Inspect comparison** link. On a warm machine with the images below, all three finish in about three minutes.
2. Open the **Invoice** comparison. In **Attempt timeline**, select **Attempt 1 · Migration** (`divergent`). **Observed behavior** opens on `Invoice retry · step 2`: the receipt is identical, but the legacy ledger has **1 row** and the candidate ledger **2 rows** (the extra row is marked ◆). **Source comparison** shows the mechanical `sizeof` → `count` migration.
3. Select **Attempt 2 · Recipe repair** (`matched`). The same step now shows **1 row on each side**; the side-by-side diff adds the `(float)` coercion that restores the PHP 5 comparison.
4. Copy the candidate **SHA-256** and click **Export replay bundle (.zip)**. The archive contains the legacy source, every attempt, `workflow.json`, `evidence.json` (digests, Docker image IDs, raw observations), a generated Kiro mini-spec and `replay.py`, which re-runs legacy and the final candidate on the recorded images and exits non-zero on any difference.

## Launch

Requires Python 3.13, Node.js 22, npm and Docker with Linux containers. Run these commands from the project directory. The web build is served by FastAPI on the loopback interface.

```sh
python -m pip install -r requirements.txt
npm ci --prefix web
npm run build --prefix web
python -m necropatch serve
```

On Windows PowerShell, use `npm.cmd` if script execution policy blocks `npm`. Open [the local workbench](http://127.0.0.1:8765). Read-only repository analysis works independently of Docker. For native verification, prepare the runtimes once:

```sh
docker pull php:5.6.40-cli
docker pull php:8.4.15-cli
docker pull python:2.7.18-slim-buster
docker pull python:3.13.9-slim
docker pull ruby:2.7.8-slim
docker pull ruby:3.3.8-slim
docker build -t necropatch-browser:1.58.2 workers/browser
docker build -t necropatch-fastapi:1 workers/fastapi
```

If your registry mirror is required, use npm’s `--registry` and `--replace-registry-host=always` flags and Docker’s `--build-arg NPM_REGISTRY=...`. Image downloads require network access. Comparison containers run offline and use resolved image IDs. Their input is streamed into a disposable filesystem. No host directory, Docker socket or model key is mounted.

## First comparison

Choose **Run Full Demo (3 Specimens)** in the header to launch the invoice, allocation and checkout comparisons. Each card links to its own result. The **Release** specimen runs Ruby 2.7.8 and 3.3.8 against an existing and a missing release manifest. Its migration changes legacy `File.exists?` calls to `File.exist?`.

Open **Invoice**, choose **Verification**, and run the supplied fixture. Both PHP versions receive the same invoice twice. Inspect attempt 1 for an extra SQLite row despite matching receipts. Attempt 2 applies a numeric coercion repair. Review the raw observations and record a decision. **Export replay bundle** includes the old and candidate sources, every attempted patch, source analysis, fixture, review history and an independent replay entry point.

**Allocation** exercises Python integer division including a negative dividend. **Checkout** runs a delegated order form against actual jQuery versions in isolated Chromium contexts. Its TypeScript candidate is compiled for each comparison. The regression suite deliberately adds a second submission handler and checks that the requests differ while the visible text agrees.

## Your own repository

Import a folder or ZIP, or enter a public GitHub owner/repository and full commit SHA. The workbench stores a read-only text snapshot in SQLite. Supported limits are 16 MiB total, 1 MiB per file and 3,000 text files. Binary files, dependency caches and environment files are outside the text snapshot. A scanner file with an unsupported grammar is inventoried. A parse error marks the file as partial.

Six Tree-sitter grammars cover JavaScript, Java, Python, PHP, Ruby and C#. The graph includes resolved or possible source links and unresolved imports. A dead-code candidate is a lexical heuristic. Review financial, policy and routing predicates against source before recording an interpretation. Exact dependency versions in supported lockfiles are sent to OSV for advisory checks. Results distinguish lookup failure, missing versions and checked packages.

In **Analysis**, select a focus file. Click a graph node to inspect a reference, a branch predicate, a dead-code candidate or an advisory. **Open source** jumps to the recorded location. For OSV findings, select the dependency lockfile and use the **Advisory** filter.

### Choose the migration target

Under **Verification → Runtime adapter**, select either the newer language runtime or **FastAPI + OpenAPI**. The service option wraps a migrated JSON stdin/stdout Python or PHP workflow in an HTTP service. PHP business logic continues to run in PHP 8.4. Each service attempt starts a real FastAPI process, fetches its OpenAPI document, checks the request and response schemas, submits an invalid request expecting HTTP 422, and replays the fixture via `POST /execute`. A request is `{"payload": ...}`. Responses carry the workflow output, exit code and stderr. SQLite observations are checked after each successful HTTP exchange.

The exported attempt contains `necropatch_gateway.py`, the migrated sources and `service-requirements.txt`. From the extracted candidate directory, install those requirements and run `python -m uvicorn necropatch_gateway:app`. The service exposes `/docs` and `/openapi.json` and requires the corresponding target interpreter on the executable path.

Each worker has a wall-clock limit of 180 seconds, including container startup. Set `NECROPATCH_WORKER_TIMEOUT` to a whole number of seconds from 1 to 600 before starting the workbench to change this limit.

Choose an adapter and edit the workflow manifest. Each named case starts with fresh state. Its ordered steps share that state. The entry point is a path in the snapshot.

- **CLI** scripts receive a JSON step on stdin and emit a JSON value or text. The observer records exit status, stdout and stderr.
- **HTTP** workflows set mode to `http` and supply steps with a relative `path`, optional `method` and JSON `body`. The Python entry must serve on port 8080. PHP runs its entry as a built-in-server router.
- **SQLite** workflows add a relative `database` filename and a `table` identifier. Optional `seed_sql` initializes synthetic schema and data identically before each case. The observer reads all committed rows after every step, retaining duplicates. PHP includes SQLite storage classes in the comparison.
- **Browser** steps support `fill`, `click`, `press` and `observe`. Set `observe` to a CSS selector for visible text. Control values, focus and requests are captured separately. Local assets are served inside the worker. `/vendor/jquery.js` selects the appropriate jQuery and `/api/` requests are recorded and receive a synthetic success response.

Existing recipes cover selected compatible constructs. Python supports simple print statements, xrange and an integer-division repair. PHP supports sizeof and a narrow legacy numeric-comparison repair. The frontend adapter converts project JavaScript files to compilable TypeScript and migrates direct jQuery event binding. Unsupported libraries, custom build systems or missing effects require a suitable fixture/adapter. A matched verdict applies to the recorded cases and observation surface.

## Interfaces and data

Run `python -m necropatch --help` for commands. Start the server before using the CLI or MCP. Use `import-folder`, `start PROJECT PROVIDER workflow.json`, `run ID`, `cancel ID`, and `export ID evidence.zip`. FastAPI documents the endpoints at [/docs](http://127.0.0.1:8765/docs). Write requests require the local header `X-Necropatch: workbench`.

Kiro reads the stdio server declaration in `.kiro/settings/mcp.json`. Its tools list adapters, list projects, retrieve analysis, start verification and read evidence. The steering, spec, task status and verification hooks are in `.kiro/`. A live invocation from Kiro itself requires opening the project in Kiro.

`NECROPATCH_HOME` changes the local database directory. Run a single server for each data directory. `NECROPATCH_URL` selects the CLI/MCP server address. Optional model repair requires an explicitly configured chat-completions endpoint, `NECROPATCH_MODEL_URL`, model ID in `NECROPATCH_MODEL`, and optional `NECROPATCH_MODEL_KEY`. A run must also opt in to send the entry source and mismatch observations. Model output can propose candidate source only. Deterministic verification controls the verdict.

## Reproduce the live model check

Start a local OpenAI-compatible inference server. With Ollama, set `NECROPATCH_MODEL_URL` to `http://127.0.0.1:11434/v1/chat/completions` and `NECROPATCH_MODEL` to an installed model from `ollama list` before starting NecroPatch. Under **Verification**, explicitly enable model repair. Each model proposal gets a new attempt, a source diff and an independent target-runtime verdict. The regression case in `specimens/rounding` exercises half-unit credits and reversals. Run `python -m pytest -q -s tests/test_model_live.py` with `NECROPATCH_MODEL_LIVE=1` to include six additional inputs withheld from the model.

## Install a trusted adapter

Install one trusted Python module under `necropatch/plugins/` exporting a `RuntimeProvider` instance. Declare its ID, label, source/target images, harness, workflow example and optional migration/repair functions. A provider reusing the Python, PHP or browser observer needs no changes to UI, storage, comparison or MCP dispatch. New observation mechanisms can supply a runner image and harness. Imported repositories never supply trusted plugins.

## Production pillars (v2)

These features extend the same evidence model; their requirements are R12–R17 in `.kiro/specs/necropatch/`.

- **Generated fixtures.** Under **Verification**, **Generate fixtures from source** derives cases from the decoded input keys, the Tree-sitter rule predicates, route literals and SQL tables. With **Calibrate on the legacy runtime**, cases that crash, warn or change between two legacy runs are dropped and listed. CLI: `python -m necropatch fixtures PROJECT --provider php5 --calibrate`.
- **Wave migration.** Set **Migration strategy** to **Dependency waves (leaves first)** for a same-interface backend adapter. The run compares a runtime-only stage and each cumulative wave with the baseline and names the first divergent stage. On the overview, **Storefront · multi-file journey** imports a five-file PHP shop whose journey shares one SQLite database across signup, order and two refunds.
- **Repair agents.** Set `NECROPATCH_MODEL_PROVIDER` to `anthropic`, `openai`, `gemini` or `ollama` (optionally `NECROPATCH_MODEL`, `NECROPATCH_MODEL_URL`, `NECROPATCH_MODEL_KEY`), then opt in per run. Claude defaults to `claude-opus-5-5` through the official SDK (`pip install anthropic`) with the API's server-side model fallback enabled. Authenticate with `ant auth login   # or set ANTHROPIC_API_KEY`. The setting without a provider still selects the OpenAI-compatible endpoint above. For OpenRouter, set the provider to `openai-compatible`, `NECROPATCH_MODEL_URL` to `https://openrouter.ai/api/v1/chat/completions`, `NECROPATCH_MODEL` to a model ID and `NECROPATCH_MODEL_KEY` to your key. Every proposal is verified in Docker, at most three times.
- **GitHub pull request.** For a matched run of a project imported from GitHub, set `NECROPATCH_GITHUB_TOKEN` (contents and pull-request write access) and click **Open GitHub pull request**, or run `python -m necropatch pull-request RUN`. The branch starts at the pinned commit; the comment holds the parity badge for the recorded cases, the caught regression's database rows, waves, diff and advisories. Screenshots are not included.
- **Shadow traffic.** Every export contains `shadow/`: run `python necropatch_shadow.py --legacy URL --candidate URL` (or `python -m necropatch shadow ...`) in front of both services. Clients always receive the legacy answer; reads are mirrored and compared, writes only with `--mirror-writes`. `/__necropatch/shadow-report` turns `cutover_ready` true after 10,000 compared requests without divergence or candidate error. `nginx.conf` shows the equivalent mirror setup.
- **Public instance.** `deploy/` builds a single-node image with Caddy TLS. Public mode requires `NECROPATCH_ALLOWED_HOSTS`, disables uploads, model repair and pull requests unless enabled, rate-limits runs and imports per client, and can run workers under gVisor (`runsc`) or Kata/Firecracker (`kata-fc`). Read `deploy/README.md` for its limits; no public instance is operated from this repository.

## Verification

Install developer test dependencies with `python -m pip install pytest httpx playwright`. Install local Chromium using `python -m playwright install chromium` for the full user-interface test. Run `python -m pytest -q tests` for offline checks. Set `NECROPATCH_LIVE=1` before running the suite to include Docker, replay, browser and plugin acceptance. The live interface test launches its own temporary server and uses a fresh database.
