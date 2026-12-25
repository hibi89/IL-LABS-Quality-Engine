"""Explicit R extensions in normalized coordinates. No additional budget is inferred."""
from functools import lru_cache
from itertools import combinations, product

from .contracts import require

PROFILES = ("R9", "R12", "R13", "R16", "R17")
REPLACEMENTS = tuple((*t,j) for t in combinations(range(4),3) for j in range(4,8))


def _patterns(row):
    return set(combinations(enumerate(row),4))


def _singles(rows):
    return [{s for row in rows if (s := tuple(row[i] for i in indices)).count(1) == 1}
            for indices in REPLACEMENTS]


@lru_cache(maxsize=5)
def extended(prefix, profile):
    """Keep R's first eight rows. The last optional row never replaces a required row."""
    require(profile in PROFILES, "unsupported extension")
    size = int(profile[1:])
    rows = [tuple(map(int,r)) for r in prefix.split()]
    used = set().union(*map(_patterns,rows))
    for distance in (2,3):
        for head in product(range(2),repeat=4):
            if len(rows) >= size - size%2:
                break
            if sum(head) == distance and all(r[:4] != head for r in rows):
                choices = (head+t for t in product(range(2),repeat=4))
                best = max(choices, key=lambda r: len(_patterns(r)-used))
                used.update(_patterns(best))
                rows.append(best)
    if size%2:
        seen = _singles(rows)
        def score(row):
            counts = [len(old | extra) for old,extra in zip(seen,_singles([row]))]
            return min(counts),sum(counts),len(_patterns(row)-used)
        candidates = (r for r in product(range(2),repeat=8) if r not in rows)
        rows.append(max(candidates,key=score))
    require(len(rows)==size, "extension size mismatch")
    return tuple(rows)


def swap_summary(q, rows):
    """Count 0..4 deviations after replacing one hypothesis axis by one other axis."""
    names = q["variables"]
    hint = q["hypothesis"]
    origin = dict(zip(names,q["baseline"])) | hint
    order = sorted(names,key=lambda k:k not in hint)
    masks = [tuple(row[names.index(k)] ^ origin[k] for k in order) for row in rows]
    groups = []
    for axes in REPLACEMENTS:
        seen = {tuple(r[i] for i in axes) for r in masks}
        groups.append(dict(axes=[order[i] for i in axes],
                           counts=[sum(sum(p)==d for p in seen) for d in range(5)]))
    columns = list(zip(*(s["counts"] for s in groups)))
    return dict(groups=groups,minimum=list(map(min,columns)),covered=list(map(sum,columns)),
                total=[16,64,96,64,16])
