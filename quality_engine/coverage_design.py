"""Optional binary design. No evaluation inputs."""
from functools import lru_cache
from itertools import combinations, product
from pathlib import Path

from .contracts import digest, keys, label, require
from .coverage_extension import PROFILES, extended, swap_summary
from .matrix import matrix

TABLES = {
    "G": "00000000 10001110 01001101 00101011 00010111 01111000 10110100 11110011",
    "R": "00000000 10001110 01001101 00101011 00010111 00111100 11000011 11110000",
    "M": "00000000 10001100 01001011 00100111 00011101 00111010 11010110 11110001",
}


def validate(q):
    keys(q, "schema id variables baseline hypothesis source profile search_budget "
         "confirmation_budget rules required_rows seed".split())
    require(q["schema"] in ("coverage-plan/1", "coverage-plan/2"), "wrong schema")
    label(q["id"])
    names, h = q["variables"], q["hypothesis"]
    require(type(names) is list and 1 <= len(names) <= 10 and
            len(set(map(label, names))) == len(names), "expected 1..10 unique flags")
    require(type(h) is dict and h.keys() <= set(names), "invalid hypothesis")
    require(q["source"] in (("reviewer", "observation") if h else ("none",)), "invalid source")
    if q["schema"] == "coverage-plan/2":
        require(q["profile"] in PROFILES and len(names)==8 and len(h)==4,
                "extended R requires eight flags and a four-axis hypothesis")
        require(q["rules"] == [] and q["required_rows"] == [],
                "extended R requires independent flags without pins")
    else:
        require(q["profile"] in (*TABLES, "BASE"), "invalid profile")
    require(type(q["baseline"]) is list and len(q["baseline"]) == len(names), "baseline width")
    require(all(type(b) is int and b in (0, 1) for b in [*q["baseline"], *h.values()]), "invalid bit")
    for key, lo, hi in [("seed", 0, 2**32-1), ("search_budget", 1, 4096),
                        ("confirmation_budget", 0, 4096)]:
        require(type(q[key]) is int and lo <= q[key] <= hi, "invalid " + key)
    if q["rules"] != [] or q["required_rows"] != []:
        from .feasible_pairs import validate_constraints
        validate_constraints(q)


@lru_cache(maxsize=32)
def _base(names):
    data, _ = matrix({n: ["0", "1"] for n in names}, [], "pairwise", 1)
    return tuple(tuple(int(item[n]) for n in names) for item in data)


def transform(q):
    names, h = q["variables"], q["hypothesis"]
    order = [n for n in names if n in h] + [n for n in names if n not in h]
    origin = dict(zip(names, q["baseline"])) | h
    rows = []
    masks = (extended(TABLES["R"],q["profile"]) if q["profile"] in PROFILES
             else TABLES[q["profile"]].split())
    for mask in masks:
        values = {n: origin[n] ^ int(bit) for n, bit in zip(order, mask)}
        rows.append([values[n] for n in names])
    return order, rows


def summarize(q, rows, base):
    names, h = q["variables"], q["hypothesis"]
    patterns = {}
    for width in range(2, min(5, len(names))+1):
        def collect(data):
            groups = {"".join(map(str, c)): set() for c in combinations(range(len(names)), width)}
            for row in data:
                for items in combinations(enumerate(row), width):
                    idx, bits = zip(*items)
                    groups["".join(map(str, idx))].add("".join(map(str, bits)))
            return groups
        a, b = collect(rows), collect(base)
        sizes = list(map(len, a.values()))
        def delta(x, y):
            return [k+":"+v for k in x for v in sorted(x[k]-y[k])]
        patterns[str(width)] = dict(count=sum(sizes), minimum=min(sizes),
                                    gained=delta(a,b), lost=delta(b,a))
    gaps = [[] for _ in range(len(h)+1)]
    target = [h[n] for n in names if n in h]
    if h:
        for values in product(range(2), repeat=len(h)):
            if not any(tuple(b for n,b in zip(names,r) if n in h) == values for r in rows):
                gaps[sum(x^y for x,y in zip(values,target))].append("".join(map(str,values)))
    result = dict(patterns=patterns, gaps=gaps, missing=[r for r in q["required_rows"] if r not in rows])
    if q["schema"] == "coverage-plan/2":
        result["swaps"] = swap_summary(q,rows)
    return result


def code_sha():
    return digest({f.name: f.read_text(encoding="utf-8") for f in sorted(Path(__file__).parent.glob("*.py"))})


def design(q):
    validate(q)
    names, h = q["variables"], q["hypothesis"]
    base = list(map(list, _base(tuple(names))))
    order, rows = names, base
    method, status, reason = q["profile"], "READY", "requested"
    feasibility = None
    if q["rules"] or q["required_rows"]:
        from .feasible_pairs import replan
        rows, reason, feasibility = replan(q)
        method, status = "CONSTRAINED", "READY" if rows else "HOLD"
    elif method == "BASE":
        pass
    elif len(names) != 8 or len(h) != 4:
        status, method = "FALLBACK", "BASE"
        reason = "no hypothesis" if not h else "unsupported dimensions"
    else:
        order, rows = transform(q)
    if len(rows) > q["search_budget"]:
        rows, status, reason = [], "HOLD", "search budget"
    using_extension = q["schema"] == "coverage-plan/2"
    options = PROFILES if using_extension else (*TABLES,"BASE")
    plan = dict(schema="design/2" if using_extension else "design/1",
                request_id=digest(q), code_sha=code_sha(), method=method,
                status=status, reason=reason, mapping=order, rows=rows,
                row_ids=list(map(digest, rows)), coverage=summarize(q, rows, base),
                excluded={m: reason if m == q["profile"] else "not selected"
                          for m in options if m != method})
    if using_extension:
        plan["row_reasons"] = [
            "R" if i < 8 else "single-axis substitution" if i == len(rows)-1 and len(rows)%2
            else "distance two" if i < 12 else "distance three"
            for i in range(len(rows))]
    if feasibility:
        plan.update(feasibility=feasibility, nodes=feasibility["nodes"])
    return dict(plan, design_id=digest(plan))
