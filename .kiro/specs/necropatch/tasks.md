# Implementation and verification

- [x] Create Kiro steering, requirements, design, tasks and hook before application code.
- [x] R1–R2. Implement read-only intake and the scanner. The six-language fixture, partial parse, dependency manifest and unsafe archive tests passed.
- [x] R3–R4. Live CPython 2.7/3.13 and PHP 5.6/8.4 Docker comparisons detected their seeded differences, repaired the candidate and passed exported replay. Run `NECROPATCH_LIVE=1 python -m pytest tests/test_live.py` with prepared images.
- [x] R3–R5. Run real CLI, HTTP and browser workflows in isolated Docker workers. Both backend HTTP adapters read a seeded SQLite balance of 42. The legacy jQuery and compiled TypeScript checkout matched. A second submit handler produced an extra order request while the visible confirmation stayed identical.
- [x] R6. Persist baseline and candidate digests, typed differences and human decisions. The PHP fixture recorded a second row of 1,250 cents on retry. Python recorded 6.5 in a case whose frozen result was 6. Both repairs matched on the next attempt. Missing observations and unavailable workers produced incomplete evidence.
- [x] R7. Add one trusted adapter file to a temporary installation. A separate settlement repository imported through the CLI, ran through MCP and the browser UI, and returned the expected net amount of 925. The UI retained the reviewer’s decision across reload.
- [x] R8. Verify cancellation, interrupted-run recovery and persisted history against a fresh database. Export each bundled workflow, unpack it and execute its independent replay against the recorded runtime images.

## Release verification

The production UI built with `npm run build --prefix web`. The release suite passed all 22 tests in 57.43 seconds with the following PowerShell commands.

```powershell
$env:NECROPATCH_LIVE = '1'
python -m pytest -q -s --tb=short --basetemp=.necropatch-test-release-02 tests
```

The original live suite covered CPython 2.7.18 and 3.13.9, PHP 5.6.40 and 8.4.15, and the Playwright Chromium worker with both jQuery versions. A separate online OSV lookup returned four advisories for jQuery 1.12.4.

## Platform upgrade verification

- [x] Verify the registered migration targets from inside Kiro. The IDE called the NecroPatch MCP `providers` tool and returned four same-interface targets and two FastAPI targets.

- [x] Verify both shipped hooks inside Kiro IDE 1.5.49. Editing the live test docstring generated a completed `verify-evidence` event. Editing the design spec in a fresh session generated a completed `sync-verification` event and an evidence update in this task list. Spec synchronization uses matched file saves because Kiro's plain Markdown checklist could change without a post-task event.
- [x] Build the Ruby and FastAPI workers. The Ruby runtime pair uses slim 2.7.8 and 3.3.8 images. The service worker combines the installed Python 3.13.9 and PHP 8.4.15 images.
- [x] Query OSV for the order-review graph example. The lockfile resolved jQuery 1.12.4, returned four advisory identifiers and displayed the lookup status as checked.
- [x] R9. Run `tests/test_model_live.py` with the local Ollama coding model and Docker. Comparison `7f8bf1b5452f4ba6a16a1ce2b81ef3cb` recorded a divergent initial migration and a matched model repair. The ledger's specified decimal policy disambiguated negative ties. The target also matched six inputs withheld from inference. The live test passed in 210.11 seconds.
- [x] R10. Replay the Ruby release manifest and Python/PHP service targets in Docker. The PHP service detected and repaired a duplicate SQLite posting across repeated HTTP requests. Both service observers verified the published request/response schemas and a 422 response to a missing payload.
- [x] R11. Drive the one-click demo through Chromium. The three real runs each yielded a matched comparison link, retained on reload. A separate browser check counted four actual OSV nodes, validated an advisory link and followed a business-rule node to its highlighted source line.

The final verification ran in two groups on the same local installation. With `NECROPATCH_LIVE=1`, `python -m pytest -q -s tests/test_live.py tests/test_interfaces.py tests/test_workbench.py tests/test_recovery.py` passed 25 tests in 651.94 seconds. With `NECROPATCH_MODEL_LIVE=1`, `python -m pytest -q -s tests/test_model_live.py` passed the live inference and held-out check in 210.11 seconds. The production UI built with `npm run build --prefix web`.

## Submission verification (2026-12-04)

- [x] With `NECROPATCH_LIVE=1`, `python -m pytest -q -s --tb=short tests` passed 25 tests and skipped the optional model test in 298.29 seconds. `npm.cmd run build` succeeded.
- [x] The header control "Run Full Demo (3 Specimens)" produced three matched runs. In Invoice, attempt 1 recorded one legacy and two candidate SQLite rows behind an identical receipt; attempt 2 recorded one row on each side. The exported bundle replayed with exit code 0.
- [x] A clean clone with a new virtual environment and empty data directory installed, built, served six adapters and reproduced the Invoice divergence and repair.

## Production pillars (v2, branch `v2-pillars`)

- [x] R12. `necropatch/fixtures.py` generates and calibrates fixtures. Without a handwritten workflow, calibrated cases ran in Docker: PHP 5.6 → 8.4 kept 6 cases and caught the regression on 4 of them before the recipe repair matched. Python 2.7 → 3.13 kept 3 cases, divergent then matched. Ruby kept 2, Storefront 7 (journey divergent then matched), and jQuery 5 cases. Null and missing-key cases stay optional: PHP 8 warns where PHP 5 is silent, and Python 3 raises a TypeError on `None <= 0`.
- [x] R13. `necropatch/topology.py` plans leaves-first waves and groups include cycles. The Storefront specimen (five PHP files, one SQLite database with a foreign key, signup → order → refund → refund) ran with the wave strategy. Every stage diverged starting with the runtime-only stage, so the diagnosis named runtime semantics; the recipe repair then matched.
- [x] R14. `necropatch/repair_agents.py` drives the Claude SDK and the OpenAI, Gemini, Ollama and OpenAI-compatible HTTP APIs, each tested against a local fake server. A live Docker test feeds a PHP `$state == 0` regression the recipe cannot repair to a fake Claude endpoint. The proposed `(float)` coercion was verified as attempt 2. No real provider key was used.
- [x] R15. `necropatch/github_pr.py` produced the autopsy and drove the full blob → tree → commit → ref → pull → comment sequence against a fake GitHub API. Incomplete, divergent, unpinned and already-delivered runs were refused. The comment carries no screenshots.
- [x] R16. `necropatch/shadow.py` relayed 10,000 identical requests and only then reported `cutover_ready`. A divergent candidate was flagged while clients kept the legacy answers. Candidate failures were counted, and writes were mirrored only on opt-in. The kit ships inside every export.
- [x] R17. `necropatch/public.py` and `deploy/` cover public mode. The API tests covered trusted hosts, the 403 upload block, the 429 limit with `Retry-After`, model and PR gates, the `--runtime` flag and the non-loopback bind guard. The `deploy/Dockerfile` image started with uploads refused and the UI served. It reported `degraded` because no Docker socket was mounted. gVisor and Kata were not available on this workstation, and no public instance is operated.

- [x] R14 with a real model. OpenRouter served `nvidia/nemotron-3-ultra-550b-a55b:free` as an OpenAI-compatible provider for `tests/test_model_live.py` (`NECROPATCH_MODEL_LIVE=1`). The first try exposed a contract gap. In JSON-object mode the model never saw the field names and answered `files` as a `{path: source}` map, so the proposal was rejected and the run stayed divergent. The instruction now spells out the JSON shape, and `parse_patch` also accepts the map form with the same path and size checks. On the rerun, comparison `dda53ec9a87e43ddb3e5a4e62e330322` diverged at migration, and the model's first proposal matched. It replaced `round` with `Decimal.quantize(ROUND_HALF_UP)`, and the six withheld credits matched. The test passed in 104.07 seconds.

### v2 verification (2026-12-04)

With `NECROPATCH_LIVE=1`, `python -m pytest -q -s --tb=short --basetemp=.necropatch-test-v2/full tests` passed 56 tests and skipped the optional real-model test in 307.51 seconds. The 26 earlier tests and the 31 tests in `tests/test_v2_pillars.py` were included. `npm.cmd run build` (type check and Vite) succeeded. After the `parse_patch` change, the 31 v2 tests passed again live in 118.11 seconds, and the skipped test passed separately with the OpenRouter model as recorded above.