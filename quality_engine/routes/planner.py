"""Finite route and feasible pair coverage. No product, outcome or oracle access."""
from itertools import combinations
from random import Random

from ..change_spec import integer, names
from ..contracts import keys, label, require, digest


def domain(request):
    keys(request, ("schema", "project", "flow", "axes", "routes", "required",
                   "fixed", "budget", "nodes", "pair_scope"), ("catalog", "isolate"))
    if "catalog" in request:
        tag = label(request["catalog"])
        require(len(tag) == 64 and set(tag) <= set("0123456789abcdef"), "invalid catalog")
    require(request["schema"] == "qe-routes/1", "wrong route schema")
    label(request["project"])
    label(request["flow"])
    n = len(names(request["axes"], 2, 8))
    if "isolate" in request:
        guards = names(request["isolate"], 1, n)
        require(set(guards) <= set(request["axes"]), "unknown blocking axis")
    routes = request["routes"]
    require(type(routes) is list and len(routes) == 1 << n, "incomplete route table")
    masks = [i for i, path in enumerate(routes) if path is not None]
    require(masks, "empty domain")
    for i in masks:
        integer(routes[i], 0, 65535)
    for field, choices in (("fixed", masks), ("required", [routes[i] for i in masks])):
        items = request[field]
        require(type(items) is list and len(items) <= len(masks)
                and all(type(i) is int and i in choices for i in items)
                and len(set(items)) == len(items), "unknown or repeated obligation")
    integer(request["nodes"], 0, 500000)
    integer(request["budget"], 0, 256)
    require(request["pair_scope"] in ("suite", "probes"), "unknown pair scope")
    if "isolate" in request:
        eligible = witnesses(request, masks)
        require(set(request["required"]) <= {routes[i] for i in eligible},
                "no isolated witness for required path")
    return n, masks


def witnesses(request, masks):
    """Other active blockers can hide a broken decision even on the right path."""
    guards = sum(1 << request["axes"].index(k) for k in request.get("isolate", []))
    return {m for m in masks if (m & guards).bit_count() <= 1}


def _problem(req):
    n, masks = domain(req)
    columns = list(combinations(range(n), 2))
    offset = len(columns)*4
    paths = {v: 1 << (offset+i) for i, v in enumerate(sorted(req["required"]))}
    universe = 0
    rows = {}
    eligible = witnesses(req, masks)
    for mask in masks:
        bits = sum(1 << (4*i + ((mask >> a) & 1)*2 + ((mask >> b) & 1))
                   for i, (a, b) in enumerate(columns))
        rows[mask] = bits | (paths.get(req["routes"][mask], 0) if mask in eligible else 0)
        universe |= rows[mask]
    for mask in req["fixed"]:
        if req["pair_scope"] == "suite":
            universe &= ~rows[mask]
        else:
            universe &= ~(rows[mask] & ~((1 << offset)-1))
    return {m: r & universe for m, r in rows.items() if r & universe}, universe, offset


def _greedy(rows, remaining, offset, rng):
    selected = []
    while remaining:
        best = 0
        ties = []
        for m, row in rows.items():
            gain = row & remaining
            score = gain.bit_count() + 15 * (gain >> offset).bit_count()
            if score > best:
                best, ties = score, [m]
            elif score == best:
                ties.append(m)
        chosen = rng.choice(ties)
        selected.append(chosen)
        remaining &= ~rows[chosen]
    # Remove redundant rows, retaining all obligations.
    suffix = 0
    prefix = [0]
    for m in selected:
        prefix.append(prefix[-1] | rows[m])
    keep = []
    for i in reversed(range(len(selected))):
        if prefix[i] | suffix != prefix[-1]:
            keep.append(selected[i])
            suffix |= rows[selected[i]]
    return list(reversed(keep))


def greedy(request, starts=1):
    """Simple public comparison arm with the same contract and redundancy removal."""
    args = _problem(request)
    return min((_greedy(*args, Random(i)) for i in range(integer(starts, 1, 1024))),
               key=lambda v: (len(v), v))


def _indices(bits):
    while bits:
        one = bits & -bits
        yield one.bit_length()-1
        bits ^= one


class _Limit(Exception):
    pass


class _Search:
    """Exact decision on bounded subtrees. A limit never certifies infeasibility."""

    def __init__(self, rows, need, limit):
        self.count = 0
        self.limit = limit
        self.rows = rows
        self.available = sum(1 << m for m in rows)
        self.support = {i: sum(1 << m for m in rows if rows[m] >> i & 1)
                        for i in _indices(need)}

    def find(self, gap, available, slots):
        if not gap:
            return []
        if slots <= 0:
            return None
        if self.count >= self.limit:
            raise _Limit
        self.count += 1
        # Each non-overlapping support needs its own row. When tight,
        # no row outside the union can be chosen. Recompute after filtering.
        while True:
            covers = [(s.bit_count(), s) for i in _indices(gap)
                      for s in (available & self.support[i],)]
            covers.sort()
            if not covers[0][0]:
                return None
            packed = taken = 0
            for _, support in covers:
                if not support & taken:
                    taken |= support
                    packed += 1
                    if packed > slots:
                        return None
            if packed < slots or taken == available:
                break
            available = taken
        candidates = _indices(covers[0][1])
        for m in sorted(candidates, key=lambda x: -(gap & self.rows[x]).bit_count()):
            # Earlier branches already considered every solution using those rows.
            available &= ~(1 << m)
            tail = self.find(gap & ~self.rows[m], available, slots-1)
            if tail is not None:
                return [m, *tail]
        return None


def _solve(rows, gap, offset, nodes, cap):
    proposal = min((_greedy(rows, gap, offset, Random(i)) for i in range(64)),
                   key=lambda v: (len(v), v))
    search = _Search(rows, gap, nodes)
    # Independent lower bounds from the path partition, pair partitions and
    # disjoint supports. Do not infer a minimum from heuristic failure.
    lower = max([int(bool(gap)), (gap >> offset).bit_count()] +
                [((gap >> j) & 15).bit_count() for j in range(0, offset, 4)])
    limited = False
    try:
        while lower < len(proposal):
            answer = search.find(gap, search.available, lower)
            if answer is not None:
                proposal = answer
                break
            lower += 1
    except _Limit:
        limited = True
    upper = len(proposal)
    state = "READY" if upper <= cap else "SHORT" if lower > cap else "UNKNOWN"
    return dict(state=state,
                lower=lower, upper=upper, minimum=lower if lower == upper else None,
                limit_hit=limited, visited=search.count, probes=proposal,
                extra=max(0, upper-cap))


def plan(request):
    result = _solve(*_problem(request), request["nodes"], request["budget"])
    return dict(schema="qe-route-plan/1", request=digest(request),
                fixed=request["fixed"][:], **result)


def supplement(request, offer, reached, attempted):
    """Propose unseen rows for missing coverage. Never discharge a failed fixed check."""
    # Rebuild the full obligation set: an unobserved fixed row earns no credit.
    rows, gap, offset = _problem(dict(request, fixed=[]))
    for mask in reached:
        bits = rows[mask]
        if request["pair_scope"] == "probes" and mask not in offer["probes"]:
            bits &= ~((1 << offset)-1)
        gap &= ~bits
    if not gap:
        return None
    options = {m: row & gap for m, row in rows.items() if m not in attempted and row & gap}
    union = 0
    for bits in options.values():
        union |= bits
    if union != gap:
        return dict(state="NO_UNSEEN_COVER", unreachable=(gap & ~union).bit_count())
    return _solve(options, gap, offset, request["nodes"], 0)
