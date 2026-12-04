"""Open a GitHub pull request with the verified candidate and post the autopsy report.

Only runs imported from a pinned GitHub revision (origin ``github@<sha>``) can be
delivered. The branch starts at that exact commit, so the pull request diff is
the migration and nothing else. The token comes from ``NECROPATCH_GITHUB_TOKEN``
on the server; it is never accepted from a request or stored.
"""
import json
import os
import re
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

API = "https://api.github.com"


def _cell(value):
    if isinstance(value, dict) and "value" in value and "storage" in value:
        value = value["value"]
    text = "NULL" if value is None else json.dumps(value) if isinstance(value, (dict, list)) else str(value)
    return text.replace("|", "\\|").replace("\n", " ")[:80]


def _ledger_table(rows):
    if not rows:
        return "_no rows_\n"
    keys = list(dict.fromkeys(k for row in rows for k in row))
    lines = ["| # | " + " | ".join(keys) + " |", "|---|" + "---|" * len(keys)]
    lines += [f"| {i + 1} | " + " | ".join(_cell(row.get(k)) for k in keys) + " |" for i, row in enumerate(rows[:20])]
    return "\n".join(lines) + "\n"


def _first_divergence(report):
    first = next((a for a in report["attempts"] if a.get("verdict") == "divergent"), None)
    if not first:
        return None
    for ci, (old, new) in enumerate(zip(report.get("baseline", []), first.get("observations", []))):
        for si, (a, b) in enumerate(zip(old["steps"], new["steps"])):
            if a != b:
                final = report["attempts"][-1]["observations"][ci]["steps"][si]
                return {"case": old["case"], "step": si + 1, "legacy": a, "broken": b, "final": final, "attempt": first["number"]}
    return None


def autopsy(run, project):
    """Markdown evidence for reviewers: verdicts, database before/after, diff, advisories."""
    r = run["report"]
    final = r["attempts"][-1] if r.get("attempts") else {}
    cases = final.get("cases", [])
    steps = sum(c["steps"] for c in cases)
    matched = r.get("verdict") == "matched"
    if matched:
        label = quote(f"100% of {len(cases)} recorded cases", safe="")
        badge = f"![Behavioral parity](https://img.shields.io/badge/behavioral_parity-{label}-brightgreen)"
    else:
        badge = "![Behavioral parity](https://img.shields.io/badge/behavioral_parity-not_established-red)"
    out = [f"## NecroPatch migration autopsy\n\n{badge}\n",
           f"**{r['provider']}** · run `{run['id']}` · verdict **{r.get('verdict')}** on {len(cases)} fixture cases / {steps} steps "
           f"(`{r.get('policy')}`). Parity covers the recorded fixtures and observation surface only.\n",
           "| Attempt | Origin | Verdict | Candidate SHA-256 |", "|---|---|---|---|"]
    out += [f"| {a['number']} | {a.get('origin')} | {a.get('verdict')} | `{a.get('digest', '')[:16]}…` |" for a in r.get("attempts", [])]
    out.append("\n| Case | Steps | Final verdict |\n|---|---|---|")
    out += [f"| {_cell(c['name'])} | {c['steps']} | {c['verdict']} |" for c in cases]
    divergence = _first_divergence(r)
    if divergence:
        out.append(f"\n### Regression caught: {_cell(divergence['case'])}, step {divergence['step']}\n")
        for side, label in (("legacy", "Legacy runtime"), ("broken", f"Attempt {divergence['attempt']} (before repair)"), ("final", "Delivered candidate")):
            obs = divergence[side]
            out.append(f"**{label}** · output `{_cell(obs.get('output'))}`")
            if "ledger" in obs:
                out.append("\n" + _ledger_table(obs["ledger"]))
            elif "requests" in obs:
                out.append(f"\nRequests: `{_cell(obs.get('requests'))}` · DOM: `{_cell(obs.get('dom'))}`\n")
    if r.get("wave_diagnosis"):
        out.append("\n### Dependency waves\n\n" + r["wave_diagnosis"] + "\n")
        out += [f"- {w['stage']}: {w['verdict']}" + (f" ({', '.join(w['files'])})" if w["files"] else "") for w in r.get("waves", [])]
    patch = final.get("patch") or ""
    out.append("\n<details><summary>Candidate patch</summary>\n\n```diff\n" + patch[:20000] + "\n```\n</details>\n")
    advisories = project.get("analysis", {}).get("advisories", {})
    findings = advisories.get("findings", [])
    out.append(f"\n### Dependency advisories ({advisories.get('status', 'not requested')})\n")
    if findings:
        out.append("This migration changes source code only; these advisories remain in the dependency lockfiles and need a separate upgrade.\n")
        out += [f"- [{f['id']}]({f['url']}) {', '.join(f.get('cves', []))} · {f['name']} {f['version']}" for f in findings[:30]]
    else:
        out.append("No advisory recorded for resolved dependencies.")
    out.append("\nThe browser worker records DOM text, focus, control values and requests; it does not capture screenshots.")
    out.append("\nReplay: download the run bundle from NecroPatch and run `python replay.py`.")
    return "\n".join(out)


class GitHub:
    def __init__(self, token, api=API):
        self.token, self.api = token, api.rstrip("/")

    def call(self, method, path, body=None):
        request = Request(self.api + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                          headers={"Authorization": "Bearer " + self.token, "Accept": "application/vnd.github+json",
                                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "necropatch",
                                   "Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=30) as response:
                return json.loads(response.read() or b"null")
        except HTTPError as e:
            detail = e.read(2000).decode(errors="replace")
            raise ValueError(f"GitHub {method} {path} failed with {e.code}: {detail[:300]}") from e


def source_of(project):
    match = re.fullmatch(r"github@([0-9a-fA-F]{40})", project.get("origin") or "")
    if not match or not re.fullmatch(r"[\w.-]+/[\w.-]+", project.get("name") or ""):
        raise ValueError("Pull requests need a project imported from a pinned GitHub revision")
    return project["name"], match[1].lower()


def open_pull_request(run, project, token=None, api=None):
    """Create branch, commit, pull request and autopsy comment; return the delivery record."""
    token = token or os.getenv("NECROPATCH_GITHUB_TOKEN")
    if not token:
        raise ValueError("Set NECROPATCH_GITHUB_TOKEN on the server to open pull requests")
    if run["status"] != "complete" or run["report"].get("verdict") != "matched":
        raise ValueError("Only a completed run with a matched verdict can be delivered")
    if run["report"].get("pull_request"):
        raise ValueError("A pull request already exists for this run")
    repo, base = source_of(project)
    final = run["report"]["attempts"][-1]["candidate"]
    legacy = project["files"]
    changed = {p: s for p, s in final.items() if legacy.get(p) != s}
    removed = [p for p in legacy if p not in final]
    if not changed and not removed:
        raise ValueError("The verified candidate is identical to the source")
    gh = GitHub(token, api or os.getenv("NECROPATCH_GITHUB_API", API))
    info = gh.call("GET", f"/repos/{repo}")
    commit = gh.call("GET", f"/repos/{repo}/git/commits/{base}")
    tree = [{"path": p, "mode": "100644", "type": "blob", "sha": gh.call("POST", f"/repos/{repo}/git/blobs", {"content": s, "encoding": "utf-8"})["sha"]}
            for p, s in sorted(changed.items())]
    tree += [{"path": p, "mode": "100644", "type": "blob", "sha": None} for p in removed]
    new_tree = gh.call("POST", f"/repos/{repo}/git/trees", {"base_tree": commit["tree"]["sha"], "tree": tree})
    message = (f"Migrate with NecroPatch ({run['report']['provider']})\n\n"
               f"Behavior verified on {len(run['report']['attempts'][-1].get('cases', []))} recorded fixture cases. Run {run['id']}.")
    new_commit = gh.call("POST", f"/repos/{repo}/git/commits", {"message": message, "tree": new_tree["sha"], "parents": [base]})
    branch = f"necropatch/{run['id'][:12]}"
    gh.call("POST", f"/repos/{repo}/git/refs", {"ref": "refs/heads/" + branch, "sha": new_commit["sha"]})
    pull = gh.call("POST", f"/repos/{repo}/pulls", {
        "title": f"NecroPatch: {run['report']['provider']} migration with behavioral evidence",
        "head": branch, "base": info["default_branch"],
        "body": f"Automated migration from `{base[:12]}`. The verification report is posted as the first comment.\n\n"
                f"Changed files: {len(changed)} · removed: {len(removed)}."})
    comment = gh.call("POST", f"/repos/{repo}/issues/{pull['number']}/comments", {"body": autopsy(run, project)})
    return {"url": pull["html_url"], "number": pull["number"], "branch": branch, "commit": new_commit["sha"],
            "comment": comment.get("html_url"), "base": base, "files": sorted(changed) + removed}
