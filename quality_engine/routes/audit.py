"""Independent set accounting for route plans and repeated V3 observations."""
from itertools import combinations

from ..contracts import canonical, require
from .planner import domain, plan, supplement


def _pairs(masks, width):
    seen = set()
    for mask in masks:
        bits = format(mask, f"0{width}b")[::-1]
        for i, j in combinations(range(width), 2):
            seen.add((i, j, bits[i]+bits[j]))
    return seen


def coverage(request, probes, confirmed):
    width, allowed = domain(request)
    possible = _pairs(allowed, width)
    used = set(confirmed)
    if request["pair_scope"] == "probes":
        used.intersection_update(probes)
    missing = possible - _pairs(used, width)
    reached = {request["routes"][m] for m in confirmed if _isolated(request, m)}
    return dict(possible_pairs=len(possible), pairs=len(possible)-len(missing),
                missing_pairs=[list(x) for x in sorted(missing)],
                reached=sorted(reached),
                missing_routes=sorted(set(request["required"])-reached),
                missing_fixed=sorted(set(request["fixed"])-set(confirmed)))


def _isolated(request, m):
    bits = format(m, f"0{len(request['axes'])}b")[::-1]
    return sum(bits[i] == "1" for i, name in enumerate(request["axes"])
               if name in request.get("isolate", [])) <= 1


def audit(request, offer):
    """Check bounds by deterministic replay, then recount coverage without planner bitsets."""
    _, allowed = domain(request)
    require(canonical(offer) == canonical(plan(request)), "proposal or input changed")
    rows = offer["probes"]
    require(len(rows) == len(set(rows)) == offer["upper"] and set(rows) <= set(allowed),
            "invalid witness")
    report = coverage(request, rows, set(rows) | set(request["fixed"]))
    require(not any(report[name] for name in ("missing_routes", "missing_pairs", "missing_fixed")),
            "incomplete witness")
    require(0 <= offer["lower"] <= len(rows) and
            (offer["state"] == "READY") == (len(rows) <= request["budget"]),
            "inconsistent budget")
    return report


def observations(request, offer, result):
    """Credit a row only if both candidate observations match the declared route."""
    reached, drift, unknown = [], [], []
    business = []
    by_mask = {row["mask"]: row for row in result["cases"]}
    selected = set(request["fixed"] + offer["probes"])
    for m in sorted(selected | set(by_mask)):
        row = by_mask.get(m)
        if row and any(row["expected"][key]["field"] != "route" for key in row["failed"]):
            business.append(m)
        if row is None or row["stability"][-1] != "stable":
            unknown.append(m)
            continue
        samples = row["samples"][-1]
        expected = request["routes"][m]
        if any(canonical(t["value"]["route"]) != canonical(expected) for t in samples):
            drift.append(m)
        else:
            reached.append(m)
    report = coverage(request, offer["probes"], reached)
    # Advisory only. Do not silently credit, call or change a reviewed plan.
    excluded = set(by_mask) | selected
    suggestions = []
    for path in report["missing_routes"]:
        options = [m for m, code in enumerate(request["routes"])
                   if code == path and m not in excluded and _isolated(request, m)]
        suggestions.append(dict(route=path, untested=options))
    return dict(**report, drift=drift, unknown=unknown, business_failures=business,
                alternatives=suggestions,
                supplement=supplement(request, offer, reached, excluded))
