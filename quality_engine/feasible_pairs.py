"""Bounded eight-flag model. Search exhaustion never proves impossibility."""
from itertools import combinations, product

from .contracts import require
from .witness import solve, _validate


def validate_constraints(q):
    pins, rules = q["required_rows"], q["rules"]
    require(len(q["variables"]) == 8 and type(pins) is list and len(pins) <= 256,
            "constraints require eight flags and up to 256 pins")
    require(all(type(r) is list and len(r) == 8 and
                all(type(b) is int and b in (0,1) for b in r) for r in pins), "invalid pin")
    require(len(set(map(tuple, pins))) == len(pins), "duplicate pin")
    _validate(model(q))
    require(len(rules) <= 120, "reserve eight witness rules")


def model(q, fixed=()):
    rules = q["rules"].copy() if isinstance(q["rules"],list) else q["rules"]
    for i, value in fixed:
        suffix = 0
        key = f"pin{i}.{suffix}"
        while any(r["id"] == key for r in rules):
            suffix += 1
            key = f"pin{i}.{suffix}"
        rules.append(dict(id=key, terms={q["variables"][i]:1}, min=value, max=value))
    return dict(schema="witness/1", id=q["id"], variables=q["variables"], rules=rules)


def legal(q, row):
    point = dict(zip(q["variables"],row))
    return all(r["min"] <= sum(c*point[n] for n,c in r["terms"].items()) <= r["max"]
               for r in q["rules"])


def pairs(row):
    return {f"{i}{j}:{row[i]}{row[j]}" for i,j in combinations(range(8),2)}


def replan(q, budget=200000):
    validate_constraints(q)
    require(type(budget) is int and 1 <= budget <= 1000000, "node cap")
    left = budget
    info = dict(possible=[], impossible=[], unknown=[], pins=[], nodes=0)
    pins = q["required_rows"]

    def classify(fixed):
        nonlocal left
        if not left:
            return "unknown"
        result = solve(model(q, fixed), left)
        left -= result["search_nodes"] + result["core_nodes"]
        if result["witnesses"]:
            return "possible"
        return "impossible" if result["status"] == "INFEASIBLE" else "unknown"

    def finish(rows, reason):
        info["nodes"] = budget-left
        return rows, reason, info

    for pin in pins:
        info["pins"].append(classify(enumerate(pin)))
    for i,j in combinations(range(8),2):
        for a,b in product(range(2), repeat=2):
            info[classify([(i,a),(j,b)])].append(f"{i}{j}:{a}{b}")
    if "impossible" in info["pins"]:
        return finish([], "pin infeasible")
    if "unknown" in info["pins"] or info["unknown"] or left < 256:
        return finish([], "UNKNOWN")
    left -= 256
    choices = [list(r) for r in product(range(2),repeat=8) if legal(q,r)]
    if not choices:
        return finish([], "INFEASIBLE")
    cap = q["search_budget"]
    if len(pins) > cap:
        return finish([], "pin budget")
    target = set(info["possible"])
    h = q["hypothesis"]
    def features(row):
        distance = sum(h[n]^v for n,v in zip(q["variables"],row) if n in h)
        return (pairs(row), {distance}, set(combinations(enumerate(row),3)),
                set(combinations(enumerate(row),4)))
    vectors = {tuple(r):features(r) for r in choices}
    def cover(rows):
        return [set().union(*(vectors[tuple(r)][i] for r in rows)) for i in range(4)]
    def best(rows, seen):
        nonlocal left
        if left < len(choices):
            left = 0
            return None
        left -= len(choices)
        return max((r for r in choices if r not in rows),
                   key=lambda r:tuple(len(a-b) for a,b in zip(vectors[tuple(r)],seen)),
                   default=None)

    def rescue():
        # Six rows suffice for up to ten independent binary columns. Relative
        # to a legal anchor, each column changes in a distinct 3-subset of
        # five slots. Two sets intersect and each has a private slot. The
        # anchor supplies 00. Equal/complementary axes share a change set.
        nonlocal left
        if cap < 6 or left < len(choices):
            return finish([], "UNKNOWN")
        left -= len(choices)
        anchor = pins[0] if pins else choices[0]
        relative = [tuple(row[i]^anchor[i] for row in choices) for i in range(8)]
        groups = list(dict.fromkeys(col for col in relative if any(col)))
        for design in combinations(combinations(range(5),3),len(groups)):
            if left < 6:
                break
            left -= 6
            changes = dict(zip(groups,design))
            trial = pins.copy() or [anchor]
            for slot in range(5):
                row = [a ^ int(slot in changes.get(col,())) for a,col in zip(anchor,relative)]
                if tuple(row) not in vectors:
                    break
                if row not in trial:
                    trial.append(row)
            else:
                if len(trial)<=cap and cover(trial)[0]==target:
                    return finish(trial,"six-row completion")
        return finish([], "UNKNOWN")
    rows = pins.copy()
    while len(rows) < cap and cover(rows)[0] != target:
        row = best(rows,cover(rows))
        if row is None:
            return finish([], "UNKNOWN")
        rows.append(row)
    # Bounded one-out replacement, keeping the mandatory prefix intact.
    while cover(rows)[0] != target:
        old = len(cover(rows)[0])
        for index in range(len(pins),len(rows)):
            trial = rows[:index]+rows[index+1:]
            row = best(trial,cover(trial))
            if row and len(cover(trial+[row])[0]) > old:
                rows = trial+[row]
                break
        else:
            return rescue()
    return finish(rows, "feasible pairs")
