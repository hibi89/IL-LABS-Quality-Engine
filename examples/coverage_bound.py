"""QE-W07C2. Exhaust the 12-row design with 11 distance <=2 leads and 1111.

Each unordered choice of four trailing columns appears at least once in the
bound below. No symmetry on the values (only on the order of columns) is used.
"""
from itertools import combinations

from quality_engine.contracts import pretty, require
from .coverage_floor import FIRST, lead

HEADS = tuple(r[:4] for r in FIRST) + lead(2)
ALL = (1 << len(HEADS))-1
FIXED = tuple(int("".join(bits),2) for bits in zip(*HEADS))


def partition(cols):
    """One nonempty row set per observed pattern."""
    groups = [ALL]
    for x in cols:
        groups = [g & value for g in groups for value in (x, ALL ^ x) if g & value]
    return groups


def singles():
    """All possible trailing columns, requiring one hit for EVERY one-axis substitution."""
    groups = tuple(combinations(FIXED, 3))
    for x in range(1, 1 << 11):  # high bit is the all-zero anchor
        if any(len(partition((x,h))) < 4 for h in FIXED):
            continue
        patterns = [list(zip(*(f"{c:012b}" for c in (*triple,x)))) for triple in groups]
        if any(not any(row.count("1")==1 for row in group) for group in patterns):
            continue
        yield x


def matrix(columns):
    """Loss of one tail and three leads, or two tails and two leads."""
    single = [sum(12-len(partition((*h,x))) for h in combinations(FIXED,3)) for x in columns]
    # Eij=Li+Lj+3Lij. Summed over six edges this charges each loss three times.
    n = len(columns)
    edges = [bytearray([255])*n for _ in columns]
    for i,x in enumerate(columns):
        # Splitting on y increases the pattern count by one for each straddled group.
        cells = [v for h in combinations(FIXED,2) for v in partition((*h,x))]
        for j in range(i):
            y = columns[j]
            if (x & y) in (0,x,y):
                continue  # the anchor supplies 00, and the pair must also cover 01,10,11
            loss = 6*12-len(cells)-sum(0 < (v & y) < v for v in cells)
            edges[i][j] = edges[j][i] = single[i]+single[j]+3*loss
    return edges


def bound(columns):
    """Necessary conditions only. A nonzero survivor count does not prove feasibility."""
    edges = matrix(columns)
    limit = 3*(70*12-781)
    stats = dict(columns=len(columns), light_edges=0, triangles=0, survivors=0)
    for i,first in enumerate(edges):
        for j,e in enumerate(first[:i]):
            # At least one of six edges is no larger than their mean.
            if 6*e > limit:
                continue
            stats["light_edges"] += 1
            # Choose a lightest edge i,j. Write u(k) = Eik + Ejk. Of the two
            # remaining vertices take k with lower u. Then 2e+2u(k) <= limit.
            for k,(a,b) in enumerate(zip(first,edges[j])):
                if min(a,b)<e or 2*(e+a+b)>limit:
                    continue
                stats["triangles"] += 1
                triple = columns[i],columns[j],columns[k]
                loss = sum(12-len(partition((*triple,h))) for h in FIXED)
                # Add just this one triple loss. All omitted terms are nonnegative.
                if 2*(e+a+b) + 3*loss <= limit:
                    stats["survivors"] += 1
    return stats


if __name__ == "__main__":
    proof = bound(list(singles()))
    require(proof["survivors"] == 0, "inconclusive bound")
    print(pretty(proof),end="")
