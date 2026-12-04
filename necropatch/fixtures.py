"""Synthesize fixture workflows from source predicates, input keys and SQL schema.

The generator reads the snapshot statically. It finds the JSON request keys a
CLI entry point reads, infers their types from names, SQL columns and
comparisons, extracts thresholds and literals from Tree-sitter branch
predicates, and emits boundary, duplicate-identifier, null/missing, hostile
string and route-journey cases. ``calibrate`` then runs the legacy runtime and
keeps only cases that execute cleanly and reproducibly, so the frozen baseline
never depends on a crash or on nondeterminism.
"""
import json
import re
from pathlib import PurePosixPath
from threading import Event

from .analysis import scan
from .runtime import Unavailable

GENERATOR = "necropatch-autofixture-v1"
LANG = {".php": "php", ".py": "python", ".rb": "ruby", ".js": "javascript"}
DECODERS = {
    "php": r"\$(\w+)\s*=\s*json_decode\(",
    "python": r"(\w+)\s*=\s*json\.loads?\(",
    "ruby": r"(\w+)\s*=\s*JSON\.parse\(",
    "javascript": r"(\w+)\s*=\s*JSON\.parse\(",
}
NUMERIC = re.compile(r"(?:^|_)(cents|amount|total|units?|qty|quantity|price|count|balance|rate|value|score|age|limit|n|number|size|credit|debit)s?$", re.I)
ARRAY = re.compile(r"(?:^|_)(lines|items|entries|list|values|amounts|rows|ids)$", re.I)
SQL_DB = [r"sqlite:([^'\"\s)]+)", r"sqlite3\.connect\(\s*['\"]([^'\"]+)['\"]", r"SQLite3::Database\.new\(\s*['\"]([^'\"]+)['\"]"]
HOSTILE = ["", "' OR '1'='1", "<script>alert(1)</script>", "Ünïcødé ✓", "0", " NP-001 ", "x" * 300]
NUMBERS = [0, 1, -1, 13, -13, 13.5, 2 ** 31]


def _language(path):
    return LANG.get(PurePosixPath(path).suffix.lower())


def _access(lang, var, key=r"([\w-]+)"):
    quoted = r"['\"]" + key + r"['\"]"
    if lang == "php":
        return [r"\$" + var + r"\[\s*" + quoted + r"\s*\]"]
    if lang == "ruby":
        return [var + r"\[\s*" + quoted + r"\s*\]", var + r"\.fetch\(\s*" + quoted]
    if lang == "javascript":
        return [var + r"\[\s*" + quoted + r"\s*\]", var + r"\.(" + (key if key != r"([\w-]+)" else r"[A-Za-z_]\w*") + r")\b"]
    return [var + r"\[\s*" + quoted + r"\s*\]", var + r"\.get\(\s*" + quoted]


def sql_schema(files):
    """Return CREATE TABLE columns, INSERT targets and the SQLite filename found in sources."""
    tables, inserts, database = {}, {}, None
    for body in files.values():
        for pattern in SQL_DB:
            if database is None and (m := re.search(pattern, body)):
                database = m[1]
        for m in re.finditer(r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+[\"`]?(\w+)[\"`]?\s*\(", body, re.I):
            depth, i, start = 1, m.end(), m.end()
            while i < len(body) and depth:
                depth += {"(": 1, ")": -1}.get(body[i], 0)
                i += 1
            columns = {}
            for part in re.split(r",(?![^()]*\))", body[start:i - 1]):
                words = part.strip().split()
                if len(words) >= 1 and words[0].upper() not in {"PRIMARY", "FOREIGN", "UNIQUE", "CHECK", "CONSTRAINT"}:
                    columns[words[0].strip("\"`")] = (words[1] if len(words) > 1 else "").upper()
            tables[m[1]] = columns
        for m in re.finditer(r"INSERT\s+(?:OR\s+\w+\s+)?INTO\s+[\"`]?(\w+)", body, re.I):
            inserts[m[1]] = inserts.get(m[1], 0) + 1
    return {"tables": tables, "inserts": inserts, "database": database}


def _routes(files, lang, var, key):
    """String literals that select a branch on this key (switch cases or equality tests)."""
    literals, blocks = [], {}
    access = "|".join(_access(lang, var, re.escape(key)))
    for body in files.values():
        for m in re.finditer(r"switch\s*\(\s*(?:" + access + r")\s*\)\s*\{", body):
            tail = body[m.end():]
            for case in re.finditer(r"case\s+['\"]([^'\"]+)['\"]\s*:(.*?)(?=case\s+['\"]|default\s*:|\n\})", tail, re.S):
                literals.append(case[1])
                blocks[case[1]] = case[2]
        for m in re.finditer(r"(?:" + access + r")\s*\)?\s*(?:===?|!==?)\s*['\"]([^'\"]+)['\"]", body):
            literals.append(m[m.lastindex])
        for m in re.finditer(r"['\"]([^'\"]+)['\"]\s*(?:===?|!==?)\s*(?:" + access + r")", body):
            literals.append(m[1])
    return list(dict.fromkeys(literals)), blocks


def _thresholds(rules, key):
    values = []
    for rule in rules:
        if key in rule["predicate"] or not values:
            for n in re.findall(r"(?<![\w.$'\"])-?\d+(?:\.\d+)?(?![\w.])", rule["predicate"]):
                number = float(n) if "." in n else int(n)
                if abs(number) < 10 ** 12:
                    values.extend([number - 1, number, number + 1])
    return values


def _base(name, kind, routes):
    if kind == "route":
        return routes[0]
    if kind == "number":
        return 7
    if kind == "array":
        return [1250, 250]
    if "mail" in name.lower():
        return "ada@example.test"
    return "NP-001"


def _browser(files, entry):
    html = files[entry]
    inputs = re.findall(r"<input[^>]*\bid=['\"]([\w-]+)['\"]", html)
    buttons = re.findall(r"<button[^>]*\bid=['\"]([\w-]+)['\"]", html)
    if not buttons:
        raise ValueError("No button with an id found in " + entry)
    cases = []
    for field in inputs[:4] or [None]:
        values = ["B-145", "", "<script>alert(1)</script>", "Ünïcødé ✓"] if field else [None]
        for value in values:
            steps = ([{"action": "fill", "selector": "#" + field, "value": value}] if field else [])
            steps += [{"action": "click", "selector": "#" + b} for b in buttons[:3]]
            cases.append({"name": f"Submit {field or 'form'} = {value!r}"[:80], "steps": steps})
    cases.append({"name": "Repeated submission", "steps": [{"action": "click", "selector": "#" + buttons[0]}] * 2})
    observe = "main" if "<main" in html else "body"
    return {"entry": entry, "mode": "browser", "observe": observe, "cases": cases[:30]}


def synthesize(files, entry=None, browser=False, include_optional=False):
    """Return a workflow plus the evidence each generated case is derived from.

    ``include_optional`` appends the null/missing-key robustness cases to the workflow.
    """
    if browser:
        entry = entry or next((p for p in files if p.endswith(".html")), None)
        if not entry:
            raise ValueError("A browser journey needs an HTML entry point")
        return {"workflow": {**_browser(files, entry), "generated": GENERATOR}, "inputs": {}, "rationale": [{"case": "*", "reason": "One journey per input field and value, clicking every identified button, plus a repeated submission."}], "sql": {}}
    candidates = [p for p in files if _language(p) and re.search(DECODERS[_language(p)], files[p])]
    entry = entry or (candidates[0] if candidates else None)
    if not entry or entry not in files or not _language(entry):
        raise ValueError("No JSON stdin entry point found; choose one explicitly")
    lang = _language(entry)
    variables = set(re.findall(DECODERS[lang], files[entry])) or {"input", "request", "data"}
    analysis = scan(files)
    schema = sql_schema(files)
    columns = {c: t for table in schema["tables"].values() for c, t in table.items()}
    keys = {}
    for path, body in files.items():
        if _language(path) != lang:
            continue
        for var in variables:
            for pattern in _access(lang, var):
                for m in re.finditer(pattern, body):
                    keys.setdefault(m[1], set()).add(f"{path}:{body.count(chr(10), 0, m.start()) + 1}")
    if not keys:
        raise ValueError("The entry point reads no recognizable request keys")
    inputs, routes = {}, {}
    for key in keys:
        var = next(iter(variables))
        literals, blocks = _routes(files, lang, var, key)
        evidence = sorted(keys[key])[:5]
        comparisons = any(re.search(r"[<>]=?\s*-?\d", r["predicate"]) and key in r["predicate"] for r in analysis["rules"])
        arithmetic = any(re.search("|".join(_access(lang, var, re.escape(key))) + r"\s*[-+*/%]", b) for b in files.values())
        column = columns.get(key, "")
        if literals:
            kind, routes[key] = "route", (literals, blocks)
        elif ARRAY.search(key):
            kind = "array"
        elif NUMERIC.search(key) or comparisons or arithmetic or any(t in column for t in ("INT", "REAL", "NUM", "DEC")):
            kind = "number"
        else:
            kind = "string"
        inputs[key] = {"type": kind, "evidence": evidence, "sql_column": column or None, "literals": literals}
    base = {k: _base(k, v["type"], v["literals"]) for k, v in inputs.items()}
    for key, (literals, blocks) in routes.items():
        # Prefer the branch that reads the most other request keys as the default route.
        score = {lit: sum(1 for other in inputs if other != key and other in blocks.get(lit, "")) for lit in literals}
        base[key] = max(literals, key=lambda lit: score[lit])
    cases, rationale, optional = [], [], []

    def add(name, steps, reason, robustness=False):
        target = optional if robustness else cases
        if len(target) < 30 and steps:
            target.append({"name": name[:80], "steps": steps[:30]})
            rationale.append({"case": name[:80], "reason": reason, "optional": robustness})

    add("Happy path", [dict(base)], "Every key at its inferred representative value.")
    for key, (literals, _) in routes.items():
        add(f"Journey through {key}", [{**base, key: lit} for lit in literals] + [{**base, key: literals[-1]}, {**base, key: "unknown"}],
            f"Each branch literal of {key} in source order, the last branch repeated (retry), then an unknown value.")
    for key, info in inputs.items():
        if info["type"] == "number":
            probes = list(dict.fromkeys(NUMBERS + _thresholds(analysis["rules"], key)))[:16]
            add(f"Boundaries for {key}", [{**base, key: v} for v in probes], "Zero, sign changes, odd values, fractions, 2^31 and predicate thresholds ±1.")
        elif info["type"] == "array":
            add(f"Collections for {key}", [{**base, key: v} for v in ([], [0], [-1250], [1250, 1250], [13.5])], "Empty, zero, negative, duplicated and fractional elements.")
        elif info["type"] == "string":
            add(f"Hostile strings for {key}", [{**base, key: v} for v in HOSTILE], "Empty, SQL injection, markup, Unicode, numeric string, padding and a 300-character value.")
    # Null and missing keys audit error handling. Runtimes often change warnings or raise
    # where the legacy version coerced silently, so these cases are opt-in.
    for key in inputs:
        add(f"Null {key}", [{**base, key: None}], f"Explicit null for {key}.", True)
        add(f"Missing {key}", [{k: v for k, v in base.items() if k != key}], f"Request without {key}.", True)
    identifiers = [k for k, v in inputs.items() if v["type"] == "string" and base[k] == "NP-001"]
    numbers = [k for k, v in inputs.items() if v["type"] == "number"]
    if identifiers or schema["tables"]:
        add("Replay identical request", [dict(base), dict(base)], "The same request twice: idempotency and duplicate postings.")
        if numbers:
            add("Duplicate id with new values", [dict(base), {**base, **{k: 13 for k in numbers}}], "A reused identifier with different amounts.")
        if identifiers:
            other = {**base, **{k: "NP-002" for k in identifiers}}
            add("Interleaved identifiers", [dict(base), other, dict(base)], "Two identifiers interleaved, the first one replayed.")
    if include_optional:
        cases = (cases + optional)[:30]
    workflow = {"entry": entry, "mode": "cli", "generated": GENERATOR, "cases": cases}
    if schema["tables"] and schema["database"] and "/" not in schema["database"].strip("./"):
        # Observe the table that records amounts: postings, journals and ledgers carry the money.
        def weight(t):
            cols = schema["tables"][t]
            amounts = sum(1 for c, typ in cols.items() if any(x in typ for x in ("INT", "REAL", "NUM", "DEC")) and "PRIMARY" not in typ)
            return (schema["inserts"].get(t, 0), amounts, len(cols))
        table = max(schema["tables"], key=weight)
        workflow.update(database=schema["database"].lstrip("./"), table=table)
    return {"workflow": workflow, "inputs": inputs, "rationale": rationale, "sql": schema,
            "optional_cases": [] if include_optional else optional}


def _clean(observation):
    return (observation.get("exit", 0) == 0 and not observation.get("stderr") and not observation.get("errors")
            and observation.get("status", 0) < 500)


def calibrate(provider, files, workflow, image, stop=None):
    """Keep only cases the legacy runtime executes cleanly and identically twice."""
    stop = stop or Event()
    provider.validate(files, workflow)

    def observe(cfg):
        try:
            return provider.observe(image, files, cfg, False, stop)
        except Unavailable:
            if len(cfg["cases"]) == 1:
                return None
            # One crashing case can abort the whole worker; retry case by case.
            return [(observe({**cfg, "cases": [case]}) or [None])[0] for case in cfg["cases"]]

    first, second = observe(workflow), observe(workflow)
    kept, dropped = [], []
    for case, a, b in zip(workflow["cases"], first or [None] * len(workflow["cases"]), second or [None] * len(workflow["cases"])):
        if a is None or b is None:
            dropped.append({"case": case["name"], "reason": "legacy worker failed"})
        elif not all(_clean(s) for s in a["steps"]):
            dropped.append({"case": case["name"], "reason": "legacy error or warning output"})
        elif json.dumps(a, sort_keys=True) != json.dumps(b, sort_keys=True):
            dropped.append({"case": case["name"], "reason": "legacy output is not reproducible"})
        else:
            kept.append(case)
    if not kept:
        raise ValueError("No generated case runs cleanly on the legacy runtime")
    return {**workflow, "cases": kept}, dropped
