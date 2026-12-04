# NecroPatch design

A local FastAPI control plane persists project snapshots, source analysis, fixture manifests, run states, attempts and human decisions in SQLite. The React/TypeScript workbench and local CLI consume the same service contracts. MCP exposes inspection and verification to Kiro.

Intake validates paths and bounds expanded content before indexing. Static analysis builds source-anchored nodes, references, predicates and package inventory. The OSV adapter associates results with exact resolved versions and an explicit lookup state.

A trusted RuntimeProvider advertises a source/target pair and an example workflow. Providers prepare source changes and launch sandbox observations through the runner. Each backend case starts with a clean database and can contain a sequence of requests sharing state. Browser journeys compare user-observable effects after matched actions. The core compares structured observations without language-specific branches.

The first executable acceptance case is a PHP idempotency retry. A changed receipt, changed ledger, unstable baseline and unavailable worker are distinct outcomes. Digests bind reports to source, fixture and candidate. Candidate repair may never rewrite the baseline.

Python and PHP accept JSON on stdin or serve HTTP over container loopback. An optional SQL seed initializes the same database for each case. The observer reads committed rows after each step. PHP records SQLite storage classes so a driver upgrade cannot silently change the result of the comparison. The browser worker compiles TypeScript, serves local assets and records calls to its simulated order API. An unexpected external service or missing resource leaves the evidence incomplete.

Ruby reuses the backend observation contract with its own stdin/stdout observer. Service-target adapters delegate migration and repair to the same-language adapter, generate a FastAPI gateway and exercise its OpenAPI schema, validation errors and responses over loopback HTTP. Each service process and its persistent ledger live for one fixture case.

Model proposals receive the declared legacy and target versions, the candidate entry file, expected and actual fixture observations and earlier unsuccessful edits. The evidence identifies the model and candidate generation method. All verdicts come from runtime observations. The graph groups reference, rule, dead-code and advisory nodes around a selected file. The demo discovers featured specimens from the registry and links each real run to its evidence.

The model repair fixture declares the ledger's decimal midpoint policy. Six held-out credit adjustments exercise the repaired behavior independently.

## Production pillars (v2)

`fixtures.py` (R12) finds the decoded input object in the entry file, the keys read from it and the literals the code branches on. It combines them with the Tree-sitter rule predicates from `analysis.scan` and a balanced-parenthesis parse of `CREATE TABLE` statements. Each key gets a type from its name and its comparisons. The generator emits a happy path, one journey through every route literal, boundaries around numeric thresholds, collections, hostile strings, an identical replay, a duplicate identifier with new values and interleaved identifiers. The observed table is the one with the most seeded rows and amount columns. Null and missing values stay optional because runtimes legitimately disagree on them. `calibrate` observes the legacy runtime twice and returns the kept workflow with the reason for each dropped case.

`topology.py` (R13) runs Tarjan's algorithm over the analysis graph and assigns each strongly connected component one level above its deepest dependency. `staged_candidates` first copies the legacy files onto the target runtime, then migrates waves cumulatively. The service compares every stage with the same frozen baseline, so the first divergent stage locates the regression. When even the runtime-only stage diverges, the diagnosis points to runtime semantics rather than a file. The Storefront specimen runs a signup, order, refund and repeated refund against one SQLite database with a foreign key.

`repair_agents.py` (R14) builds one JSON context from the legacy and candidate sources, the typed differences, the frozen baseline, the observed candidate result and earlier attempts. Claude uses the official Anthropic SDK with a JSON-schema output, high effort and the API's server-side model fallback. The other providers use their own HTTP APIs in JSON mode. `parse_patch` rejects unknown paths, unsafe paths and oversized files, and the service records the provider, model and rationale on the attempt. The verdict still comes from Docker.

`github_pr.py` (R15) uses the Git Data API: blobs, a tree on top of the pinned commit, a commit, a `necropatch/<run>` ref, the pull request and an issue comment. The autopsy is generated from the stored run: badge, attempts, cases, ledger tables for the first caught regression, waves, unified diff and OSV advisories. The run records the delivery so a second request is refused.

`shadow.py` (R16) is a standard-library proxy shipped in every export with an Nginx mirror configuration. The legacy origin answers the client before any comparison result matters. A thread pool replays the request on the candidate and compares status, the configured headers and canonical JSON. Counters, recent divergences and the cutover decision are served at `/__necropatch/shadow-report`. Every divergence and candidate error is also appended to a JSON-lines log.

`public.py` (R17) reads public mode from the environment. The API adds trusted-host checks, an upload block, sliding-window limits keyed by client address and the `health` and `capabilities` endpoints. The runner adds `--runtime` when `NECROPATCH_DOCKER_RUNTIME` names `runsc`, `kata-fc` or another validated runtime. `deploy/` contains the image build, a Compose file with Caddy for TLS and the operating limits.
