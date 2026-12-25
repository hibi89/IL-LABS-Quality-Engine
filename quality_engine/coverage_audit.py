"""Independent projection audit. The frozen table is transcribed as bytes."""
from itertools import combinations, product

from .contracts import canonical, digest, require
from .matrix import matrix

GOLD = {
    "G": bytes.fromhex("00 8e 4d 2b 17 78 b4 f3"),
    "R": bytes.fromhex("00 8e 4d 2b 17 3c c3 f0"),
    "M": bytes.fromhex("00 8c 4b 27 1d 3a d6 f1"),
}
GOLD["R9"] = GOLD["R"] + bytes.fromhex("18")
GOLD["R12"] = GOLD["R"] + bytes.fromhex("5a 66 99 a5")
GOLD["R13"] = GOLD["R12"] + bytes.fromhex("18")
GOLD["R16"] = GOLD["R12"] + bytes.fromhex("71 b2 d4 e8")
GOLD["R17"] = GOLD["R16"] + bytes.fromhex("0f")


def restore(request):
    names, guess = request["variables"], request["hypothesis"]
    columns = sorted(range(8), key=lambda i: names[i] not in guess)
    origin = [guess.get(n, b) for n, b in zip(names, request["baseline"])]
    return [[v ^ ((byte >> (7 - columns.index(i))) & 1)
             for i, v in enumerate(origin)] for byte in GOLD[request["profile"]]]


def reference(names):
    data, _ = matrix({n: ["0", "1"] for n in names}, [], "pairwise", 1)
    return [[int(item[n]) for n in names] for item in data]


def projections(request, rows, base):
    names, guess = request["variables"], request["hypothesis"]
    result = {}
    for k in range(2, min(len(names), 5) + 1):
        sizes, gained, lost = [], [], []
        for axes in combinations(range(len(names)), k):
            def patterns(table):
                return {"".join(str(row[i]) for i in axes) for row in table}
            new, old = patterns(rows), patterns(base)
            sizes.append(len(new))
            prefix = "".join(map(str, axes)) + ":"
            gained.extend(prefix + x for x in sorted(new - old))
            lost.extend(prefix + x for x in sorted(old - new))
        result[str(k)] = dict(count=sum(sizes), minimum=min(sizes), gained=gained, lost=lost)
    active = [i for i, n in enumerate(names) if n in guess]
    seen = {tuple(row[i] for i in active) for row in rows}
    gaps = [[] for _ in range(len(active)+1)]
    if active:
        for p in product(range(2), repeat=len(active)):
            if p not in seen:
                d = sum(v != guess[names[i]] for i, v in zip(active, p))
                gaps[d].append("".join(map(str, p)))
    summary = dict(patterns=result, gaps=gaps, missing=[r for r in request["required_rows"] if r not in rows])
    if request.get("schema") == "coverage-plan/2":
        groups = []
        for triple in combinations(active,3):
            for i,name in enumerate(names):
                if i in active:
                    continue
                axes = [names[j] for j in triple] + [name]
                counts = [0]*5
                actual = {tuple(r[j] for j in (*triple,i)) for r in rows}
                for p in actual:
                    distance = sum(p[j] != guess[axes[j]] for j in range(3))
                    counts[distance + int(p[3] != request["baseline"][i])] += 1
                groups.append(dict(axes=axes,counts=counts))
        summary["swaps"] = dict(groups=groups,total=[16,64,96,64,16],
            minimum=[min(g["counts"][d] for g in groups) for d in range(5)],
            covered=[sum(g["counts"][d] for g in groups) for d in range(5)])
    return summary


def check_rows(rows, expected):
    require(type(rows) is list, "expected row list")
    actual, goal = list(map(canonical, rows)), list(map(canonical, expected))
    issues = []
    if len(set(actual)) != len(rows):
        issues.append("duplicate")
    if actual != goal:
        issues.append("order" if sorted(actual) == sorted(goal) else "membership")
    return dict(issues=issues, positions=[i+1 for i in range(max(len(actual), len(goal)))
                                         if actual[i:i+1] != goal[i:i+1]])


def audit(request, submitted):
    # Planning metadata is regenerated; never select the branch from submitted fields.
    from .coverage_design import design
    expected = design(request)
    require(type(submitted) is dict, "expected plan object")
    names, hint = request["variables"], request["hypothesis"]
    baseline = reference(names)
    if request["rules"] or request["required_rows"]:
        rows = expected["rows"]
        require(expected["method"] == "CONSTRAINED", "constraints bypassed")
    else:
        fixed = len(names) == 8 and len(hint) == 4 and request["profile"] in GOLD
        rows = restore(request) if fixed else baseline
        method = request["profile"] if fixed else "BASE"
        status = "READY" if method == request["profile"] else "FALLBACK"
        if len(rows) > request["search_budget"]:
            status, rows = "HOLD", []
        mapping = sorted(names, key=lambda n: n not in hint) if fixed else names
        require((expected["status"], expected["method"], expected["mapping"]) ==
                (status, method, mapping), "wrong selection")
    require(canonical(rows) == canonical(expected["rows"]) and
            len(set(map(canonical, rows))) == len(rows), "planner order or uniqueness mismatch")
    errors = check_rows(submitted.get("rows", []), rows)
    coverage = projections(request, rows, baseline)
    require(coverage == expected["coverage"], "planner projection mismatch")
    require(len(rows) <= request["search_budget"], "over budget")
    if expected["method"] == "CONSTRAINED":
        model = expected["feasibility"]
        valid = []
        for row in product(range(2), repeat=8):
            values = dict(zip(request["variables"], row))
            if all(r["min"] <= sum(values[n]*w for n,w in r["terms"].items()) <= r["max"]
                   for r in request["rules"]):
                valid.append(list(row))
        universe = {f"{i}{j}:{a}{b}" for i,j in combinations(range(8),2)
                    for a,b in product(range(2),repeat=2)}
        feasible = {f"{i}{j}:{r[i]}{r[j]}" for r in valid for i,j in combinations(range(8),2)}
        buckets = [model[k] for k in ("possible", "impossible", "unknown")]
        pins = request["required_rows"]
        require(len(model["pins"])==len(pins) and
                all(s=="unknown" or s==("possible" if r in valid else "impossible")
                    for r,s in zip(pins,model["pins"])), "pin classification mismatch")
        require(bool(rows)==(expected["status"]=="READY"), "invalid constrained status")
        require(set().union(*buckets) == universe and sum(map(len,buckets)) == 112 and
                set(buckets[0]) <= feasible and not feasible.intersection(buckets[1]), "model mismatch")
        if rows:
            require(not buckets[2] and all(r in valid for r in rows) and
                    rows[:len(request["required_rows"])] == request["required_rows"] and
                    coverage["patterns"]["2"]["count"] == len(feasible), "incomplete constrained plan")
    if rows:
        require(not coverage["missing"], "missing pin")
        if len(request["variables"]) == 8 and expected["method"] != "CONSTRAINED":
            require(coverage["patterns"]["2"]["count"] == 112, "pair loss")
    fields = sorted(k for k in submitted.keys() | expected.keys()
                    if k not in submitted or k not in expected or
                    canonical(submitted[k]) != canonical(expected[k]))
    if digest({k: v for k, v in submitted.items() if k != "design_id"}) != submitted.get("design_id"):
        errors["issues"].append("fingerprint")
    return dict(errors, fields=fields, verified=not fields and not errors["issues"],
                design_id=expected["design_id"], coverage=coverage)
