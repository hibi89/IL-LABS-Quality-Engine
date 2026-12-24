"""Deterministic, bounded covering arrays on independent categorical domains."""
import math
from itertools import combinations, product

from .contracts import label, require


def walk(size, step, start=0):
    """Enumerate a full cycle. Step must be coprime to the domain size."""
    require(type(size) is int and size > 0 and type(start) is int, "invalid cycle")
    require(type(step) is int and step > 0 and math.gcd(step, size) == 1,
            "stride must be positive and coprime to grid size")
    for index in range(size):
        yield (start + index * step) % size


def pairs(row):
    return set(combinations(enumerate(row), 2))


def matrix(factors, pinned, mode, stride):
    require(type(factors) is dict and 1 <= len(factors) <= 10, "expected 1..10 factors")
    names = sorted(label(n) for n in factors)
    for name in names:
        values = factors[name]
        require(type(values) is list and 1 <= len(values) <= 64, "expected 1..64 levels")
        require(len({label(v) for v in values}) == len(values), "duplicate level")
    size = math.prod(len(v) for v in factors.values())
    require(size <= 4096, "grid exceeds 4096 rows")
    require(mode in ("pairwise", "full"), "unknown matrix mode")
    require(type(pinned) is list and len(pinned) <= size, "invalid pinned rows")
    rows = list(product(*(factors[n] for n in names)))
    indices = {row: i for i, row in enumerate(rows)}
    order = list(walk(size, stride))
    selected = []
    for pin in pinned:
        require(type(pin) is dict and pin.keys() == factors.keys(), "pin all axes")
        row = tuple(label(pin[n]) for n in names)
        require(row in indices and indices[row] not in selected, "invalid or duplicate pin")
        selected.append(indices[row])

    reserved = set(selected)
    candidates = [i for i in order if i not in reserved]
    coverage = [pairs(row) for row in rows]
    universe = set().union(*coverage)
    if mode == "full" or len(names) <= 2:
        selected.extend(candidates)
    else:
        left = universe.copy()
        for i in selected:
            left.difference_update(coverage[i])
        # Reverse index for incremental greedy gain updates. A tie follows the walk.
        hits = {p: [] for p in left}
        gains = {}
        for i in candidates:
            new = coverage[i] & left
            gains[i] = len(new)
            for p in new:
                hits[p].append(i)
        while left:
            best = max(gains, key=gains.get)
            selected.append(best)
            for p in coverage[best] & left:
                left.remove(p)
                for index in hits[p]:
                    gains[index] -= 1
    covered = set().union(*(coverage[i] for i in selected))
    require(covered == universe and len(set(selected)) == len(selected), "matrix coverage failed")
    summary = {"mode": mode, "total_rows": size, "selected_rows": len(selected),
               "pinned": len(pinned), "pairs": len(universe), "covered_pairs": len(covered)}
    return [dict(zip(names, rows[i])) for i in selected], summary
