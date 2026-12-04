"""Plan a multi-file migration as dependency waves, leaves first.

Files that depend on nothing are migrated first; a file is scheduled after
every file it includes or calls. Strongly connected components (include
cycles) migrate together. Each staged candidate keeps unscheduled files in
their legacy form so a divergence can be attributed to the runtime itself or
to the first wave whose edits introduced it.
"""


def _components(nodes, deps):
    """Tarjan's strongly connected components, iterative."""
    index, low, stack, on, out, counter = {}, {}, [], set(), [], [0]
    for root in sorted(nodes):
        if root in index:
            continue
        work = [(root, iter(sorted(deps[root])))]
        index[root] = low[root] = counter[0]; counter[0] += 1
        stack.append(root); on.add(root)
        while work:
            node, children = work[-1]
            advanced = False
            for child in children:
                if child not in index:
                    index[child] = low[child] = counter[0]; counter[0] += 1
                    stack.append(child); on.add(child)
                    work.append((child, iter(sorted(deps[child]))))
                    advanced = True
                    break
                if child in on:
                    low[node] = min(low[node], index[child])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                group = []
                while True:
                    item = stack.pop(); on.discard(item); group.append(item)
                    if item == node:
                        break
                out.append(sorted(group))
    return out


def plan_waves(analysis):
    """Return waves of source files; wave 0 holds files with no in-snapshot dependency."""
    nodes = {f["path"] for f in analysis["files"] if f["language"] != "other"}
    deps = {n: set() for n in nodes}
    for edge in analysis["edges"]:
        if edge["source"] in nodes and edge["target"] in nodes and edge["source"] != edge["target"] \
                and edge["confidence"] in ("resolved", "possible"):
            deps[edge["source"]].add(edge["target"])
    groups = _components(nodes, deps)
    owner = {n: i for i, g in enumerate(groups) for n in g}
    level = {}
    # Tarjan emits components in reverse topological order: dependencies first.
    for i, group in enumerate(groups):
        targets = {owner[d] for n in group for d in deps[n]} - {i}
        level[i] = 1 + max((level[t] for t in targets), default=-1)
    waves = {}
    for i, group in enumerate(groups):
        waves.setdefault(level[i], []).extend(group)
    return [{"wave": k, "files": sorted(waves[k]),
             "cycle": any(len(g) > 1 for i, g in enumerate(groups) if level[i] == k)}
            for k in sorted(waves)]


def staged_candidates(provider, files, cfg, waves):
    """Runtime-only stage, then one cumulative candidate per wave."""
    migrated = provider.migrate(files, cfg)
    extra = {p: s for p, s in migrated.items() if p not in files}
    stages, done = [{"stage": "Runtime only", "files": [], "candidate": dict(files)}], set()
    for i, wave in enumerate(waves):
        done.update(wave["files"])
        candidate = {p: migrated.get(p, s) if p in done else s for p, s in files.items()}
        if i == len(waves) - 1:
            candidate.update(extra)
        stages.append({"stage": f"Wave {wave['wave']}", "files": wave["files"], "candidate": candidate})
    return stages


def diagnose(stages):
    """Name where a divergence first appears across the staged candidates."""
    verdicts = [s.get("verdict") for s in stages]
    if not stages:
        return "No staged verification."
    if verdicts[0] == "divergent":
        return "The legacy source already diverges on the target runtime before any edit: the regression comes from runtime semantics."
    for previous, stage in zip(stages, stages[1:]):
        if stage.get("verdict") == "divergent" and previous.get("verdict") == "matched":
            return f"First divergence after {stage['stage']}: " + ", ".join(stage["files"]) + "."
    if all(v == "matched" for v in verdicts):
        return "Every wave preserved the recorded behavior."
    return "Some stages produced incomplete evidence; see each stage."
