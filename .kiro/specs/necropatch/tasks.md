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

The live suite covered CPython 2.7.18 and 3.13.9, PHP 5.6.40 and 8.4.15, and the Playwright Chromium worker with both jQuery versions. A separate online OSV lookup returned four advisories for jQuery 1.12.4. The shipped model integration requires a configured endpoint. A credentialed model call and hook activation inside Kiro IDE remain unverified.
