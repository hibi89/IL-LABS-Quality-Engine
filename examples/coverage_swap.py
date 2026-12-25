"""QE-W07B. Exploratory trailing-column selection under one mistaken axis."""
from itertools import product, combinations

from quality_engine.contracts import pretty, require
from .coverage_study import proposal

SWAPS = [a+(b,) for a in combinations(range(4),3) for b in range(4,8)]
ALL = list(combinations(range(8),4))


def decode(mask):
    return tuple((mask>>i)&1 for i in range(8))


def patterns(row):
    return set(combinations(enumerate(row),4))


def adjusted(original):
    rows = original[:8]
    seen = set().union(*map(patterns,rows))
    for ref in original[8:]:
        def rank(row):
            new = patterns(row)
            counts = [0]*len(SWAPS)
            for coords in seen | new:
                axes, bits = zip(*coords)
                if sum(bits)==1 and axes in SWAPS:
                    counts[SWAPS.index(axes)] += 1
            return sorted(counts), len(new-seen)
        best = max((ref[:4]+tail for tail in product(range(2),repeat=4)),key=rank)
        seen.update(patterns(best))
        rows.append(best)
    return rows


def assess(rows):
    def observed(axes):
        return {tuple(r[i] for i in axes) for r in rows}
    require(sum(len(observed(a)) for a in combinations(range(8),2))==112,"lost pair")
    counts = [sum(sum(p)==1 for p in observed(a)) for a in SWAPS]
    return dict(rows=["".join(map(str,r)) for r in rows], minimum=min(counts),
                swapped=sum(counts), per_set=counts, C4=sum(len(observed(a)) for a in ALL))


def compare():
    result = {}
    for cap in (8,12,16):
        original = list(map(decode,proposal("R",812,cap,True)))
        changed = adjusted(original)
        require(original[:8]==changed[:8] and
                [r[:4] for r in original]==[r[:4] for r in changed],"changed focus")
        a,b = assess(original), assess(changed)
        result[str(cap)] = dict(original=a, adjusted=b,
            meets=b["minimum"]>a["minimum"] and b["C4"]>=a["C4"])
    return result


if __name__=="__main__":
    print(pretty(compare()))
