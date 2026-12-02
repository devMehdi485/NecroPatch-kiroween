# NecroPatch

A local migration workbench for inspecting repositories and testing whether a specific workflow changes during a migration. The browser, CLI and Kiro MCP tools use the same projects and evidence history.

## Launch

Requires Python 3.13, Node.js 22, npm and Docker with Linux containers. Run these commands from the project directory. The web build is served by FastAPI on the loopback interface.

```sh
python -m pip install -r requirements.txt
npm ci --prefix web
npm run build --prefix web
python -m necropatch serve
```

Open [the local workbench](http://127.0.0.1:8765). Read-only repository analysis works independently of Docker. For native verification, prepare the runtimes once:

```sh
docker pull php:5.6.40-cli
docker pull php:8.4.15-cli
docker pull python:2.7.18-slim-buster
docker pull python:3.13.9-slim
docker build -t necropatch-browser:1.58.2 workers/browser
```

If your registry mirror is required, use npm’s `--registry` and `--replace-registry-host=always` flags and Docker’s `--build-arg NPM_REGISTRY=...`. Image downloads require network access. Comparison containers run offline and use resolved image IDs. Their input is streamed into a disposable filesystem. No host directory, Docker socket or model key is mounted.

## First comparison

Open **Invoice**, choose **Verification**, and run the supplied fixture. Both PHP versions receive the same invoice twice. Inspect attempt 1 for an extra SQLite row despite matching receipts. Attempt 2 applies a numeric coercion repair. Review the raw observations and record a decision. **Export replay bundle** includes the old and candidate sources, every attempted patch, source analysis, fixture, review history and an independent replay entry point.

**Allocation** exercises Python integer division including a negative dividend. **Checkout** runs a delegated order form against actual jQuery versions in isolated Chromium contexts. Its TypeScript candidate is compiled for each comparison. The regression suite deliberately adds a second submission handler and checks that the requests differ while the visible text agrees.

## Your own repository

Import a folder or ZIP, or enter a public GitHub owner/repository and full commit SHA. The workbench stores a read-only text snapshot in SQLite. Supported limits are 16 MiB total, 1 MiB per file and 3,000 text files. Binary files, dependency caches and environment files are outside the text snapshot. A scanner file with an unsupported grammar is inventoried. A parse error marks the file as partial.

Six Tree-sitter grammars cover JavaScript, Java, Python, PHP, Ruby and C#. The graph includes resolved or possible source links and unresolved imports. A dead-code candidate is a lexical heuristic. Review financial, policy and routing predicates against source before recording an interpretation. Exact dependency versions in supported lockfiles are sent to OSV for advisory checks. Results distinguish lookup failure, missing versions and checked packages.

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

## Adding a runtime

Install one trusted Python module under `necropatch/plugins/` exporting a `RuntimeProvider` instance. Declare its ID, label, source/target images, harness, workflow example and optional migration/repair functions. A provider reusing the Python, PHP or browser observer needs no changes to UI, storage, comparison or MCP dispatch. New observation mechanisms can supply a runner image and harness. Imported repositories never supply trusted plugins.

## Verification

Install developer test dependencies with `python -m pip install pytest httpx playwright`. Install local Chromium using `python -m playwright install chromium` for the full user-interface test. Run `python -m pytest -q tests` for offline checks. Set `NECROPATCH_LIVE=1` before running the suite to include Docker, replay, browser and plugin acceptance. The live interface test launches its own temporary server and uses a fresh database.
