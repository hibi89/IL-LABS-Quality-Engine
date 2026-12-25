"""Bounded search for two distinct feasible assignments to binary linear rules."""
from .contracts import digest, keys, label, require


def _integer(value):
    require(type(value) is int and abs(value) <= 10**15, "expected bounded integer")
    return value


def _validate(spec):
    keys(spec, ["schema", "id", "variables", "rules"])
    require(spec["schema"] == "witness/1", "expected witness/1")
    label(spec["id"])
    names, rules = spec["variables"], spec["rules"]
    require(type(names) is list and 1 <= len(names) <= 256, "expected 1..256 variables")
    weight = {label(name): 0 for name in names}
    require(len(weight) == len(names), "duplicate variable")
    require(type(rules) is list and len(rules) <= 128, "expected up to 128 rules")
    seen = set()
    for rule in rules:
        keys(rule, ["id", "terms", "min", "max"])
        name = label(rule["id"])
        require(name not in seen, "duplicate rule")
        seen.add(name)
        require(_integer(rule["min"]) <= _integer(rule["max"]), "reversed interval")
        terms = rule["terms"]
        require(type(terms) is dict and terms, "expected nonempty terms")
        for key, value in terms.items():
            require(key in weight and _integer(value) != 0, "unknown variable or zero term")
            weight[key] += abs(value)
    return sorted(weight, key=lambda k: (-weight[k], k))


def _search(names, rules, budget, limit):
    # At each node, lo/hi enclose all completions, including negative terms.
    lower = [sum(min(0, c) for c in r["terms"].values()) for r in rules]
    upper = [sum(max(0, c) for c in r["terms"].values()) for r in rules]
    edges = {k: [] for k in names}
    for i, rule in enumerate(rules):
        for k, c in rule["terms"].items():
            edges[k].append((i, c))
    found, visited, pruned = [], 0, 0
    point = {}

    def visit(depth):
        nonlocal visited, pruned
        if visited == budget:
            return False
        visited += 1
        if any(upper[i] < r["min"] or lower[i] > r["max"] for i, r in enumerate(rules)):
            pruned += 1
            return True
        if depth == len(names):
            found.append(dict(point))
            return True
        key = names[depth]
        for bit in (0, 1):
            point[key] = bit
            for i, c in edges[key]:
                lower[i] += bit*c - min(0, c)
                upper[i] += bit*c - max(0, c)
            complete = visit(depth + 1)
            for i, c in edges[key]:
                lower[i] -= bit*c - min(0, c)
                upper[i] -= bit*c - max(0, c)
            if not complete or len(found) >= limit:
                return False
        return True

    exhausted = visit(0)
    return found, exhausted, visited, pruned


def _satisfied(point, rule):
    total = sum(point[k] * c for k, c in rule["terms"].items())
    return rule["min"] <= total <= rule["max"]


def solve(spec, budget=20000):
    """One shared node budget covers classification and conflict reduction."""
    names = _validate(spec)
    require(type(budget) is int and 1 <= budget <= 1_000_000, "invalid node budget")
    rules = spec["rules"]
    points, exhausted, nodes, pruned = _search(names, rules, budget, 2)
    require(all(_satisfied(p, r) for p in points for r in rules), "invalid witness")
    if len(points) == 2:
        require(points[0] != points[1], "repeated witness")
        status = "MULTIPLE"
    elif not exhausted:
        status = "UNKNOWN"
    else:
        status = "UNIQUE" if points else "INFEASIBLE"

    # Drop a rule only after the smaller set is proven infeasible.
    core, minimal, extra = [], None, 0
    if status == "INFEASIBLE":
        core, minimal = list(rules), True
        for rule in rules:
            if nodes + extra >= budget:
                minimal = False
                break
            trial = [r for r in core if r is not rule]
            example, done, cost, _ = _search(names, trial, budget - nodes - extra, 1)
            extra += cost
            if not example:
                if not done:
                    minimal = False
                    break
                core = trial
    return {"schema": "witness-result/1", "id": spec["id"], "model_id": digest(spec),
            "status": status, "budget": budget, "search_nodes": nodes,
            "pruned_nodes": pruned, "core_nodes": extra, "witnesses": points,
            "different": sorted(k for k in names if points[0][k] != points[1][k])
            if len(points) == 2 else [],
            "conflict": [r["id"] for r in core], "inclusion_minimal": minimal,
            "application_check": "NOT_RUN"}


def replay_spec(model, result, expected):
    """Only a separately supplied oracle can turn model candidates into checks."""
    require(type(result) is dict and "budget" in result and
            digest(result) == digest(solve(model, result["budget"])), "stale or altered search result")
    require(result["witnesses"], "no inputs to replay")
    return {"schema": 1, "project": model["id"], "checks": [
        {"id": "w." + result["model_id"], "part": "functional", "cases": [
            {"input": p.copy(), "expect": expected(p.copy())} for p in result["witnesses"]]}]}


def probe_rows(baseline, hypothesis):
    """Spend the original binary test budget on a hypothesis and its one-bit neighbors.

    For independent flags only. The caller supplies the legal rows and the
    proposed trigger. Preserves original rows as fillers, never mutates them.
    """
    require(type(baseline) is list and baseline and type(baseline[0]) is dict,
            "expected binary baseline")
    names = sorted(label(k) for k in baseline[0])
    require(1 <= len(names) <= 256 and len(baseline) <= 4096, "unsupported baseline size")
    require(type(hypothesis) is dict and hypothesis and hypothesis.keys() <= set(names),
            "unknown or empty trigger")
    require(len(baseline) > len(hypothesis), "budget cannot cover one-bit neighbors")
    for i, row in enumerate([*baseline, hypothesis]):
        require(type(row) is dict and (i == len(baseline) or row.keys() == baseline[0].keys())
                and all(type(v) is int and v in (0, 1) for v in row.values()), "expected binary rows")
    require(len({tuple(row[k] for k in names) for row in baseline}) == len(baseline),
            "duplicate baseline row")
    chosen = {}
    for i, change in enumerate([None, *sorted(hypothesis)]):
        row = {**baseline[i], **hypothesis}
        if change is not None:
            row[change] ^= 1
        chosen[tuple(row[k] for k in names)] = row
    for row in baseline:
        if len(chosen) == len(baseline):
            break
        chosen.setdefault(tuple(row[k] for k in names), dict(row))
    return list(chosen.values())


def probe_plan(spec):
    """Offer a fixed-budget probe and a pair-complete extension side by side."""
    from .matrix import matrix, pairs

    keys(spec, ["schema", "variables", "hypothesis"])
    require(spec["schema"] == "probe/1", "expected probe/1")
    names = spec["variables"]
    require(type(names) is list and 2 <= len(names) <= 10, "expected 2..10 independent flags")
    factors = {label(k): ["0", "1"] for k in names}
    require(len(factors) == len(names), "duplicate variable")
    rows, summary = matrix(factors, [], "pairwise", 1)
    base = [{k: int(v) for k, v in row.items()} for row in rows]
    probes = probe_rows(base, spec["hypothesis"])
    pinned = [{k: str(v) for k, v in row.items()} for row in probes]
    full, _ = matrix(factors, pinned, "pairwise", 1)
    complete = [{k: int(v) for k, v in row.items()} for row in full]
    covered = set().union(*(pairs(tuple(row[k] for k in sorted(names))) for row in probes))
    return {"schema": "probe-result/1", "model_id": digest(spec), "baseline": base,
            "fixed_budget": probes, "pairs_total": summary["pairs"],
            "pairs_covered": len(covered), "pair_complete": complete,
            "application_check": "NOT_RUN"}
