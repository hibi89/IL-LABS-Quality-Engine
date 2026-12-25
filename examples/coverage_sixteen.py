"""QE-W07C3. Explore one/two row edits and re-anchored four-column projections."""
from collections import Counter
from functools import lru_cache
from itertools import combinations, product
from math import comb

from quality_engine.contracts import pretty, require
from .coverage_floor import TAILS, COLUMNS, SWAPS, projection
from .coverage_study import proposal


def parity(frame):
    return tuple(lead + ("0000" if lead == "0000" else "".join(
        str((lead.count("1")-int(x)+int(f))%2) for x,f in zip(lead,frame))) for lead in TAILS)


def rotate(rows):
    for group in COLUMNS:
        order = group + tuple(i for i in range(8) if i not in group)
        mapped = ["".join(row[j] for j in order) for row in rows]
        if len({r[:4] for r in mapped}) != 16:
            continue
        for origin in mapped:
            yield tuple(sorted(f"{int(origin,2)^int(x,2):08b}" for x in mapped))


def edits():
    for frame in TAILS:
        start = list(parity(frame))
        yield 0, tuple(start)
        for count in (1,2):
            for subset in combinations(range(1,16),count):
                options = [tuple(TAILS[i]+t for t in TAILS if t != start[i][4:]) for i in subset]
                for changes in product(*options):
                    rows = start.copy()
                    for i, row in zip(subset, changes):
                        rows[i] = row
                    yield count, tuple(rows)


@lru_cache(maxsize=256)
def features(row):
    c4, singles = projection(row)
    triples = sum(1 << (i*8+int("".join(row[j] for j in a),2))
                  for i,a in enumerate(combinations(range(8),3)))
    doubles = sum(1 << (i*16+int("".join(row[j] for j in a),2))
                  for i,a in enumerate(SWAPS) if sum(int(row[j]) for j in a)==2)
    return c4, singles, triples, doubles


def metrics(rows):
    c4 = single = c3 = double = 0
    for row in rows:
        a,b,c,d = features(row)
        c4 |= a
        single |= b
        c3 |= c
        double |= d
    low = min(((single>>i)&15).bit_count() for i in range(0,64,4))
    return c4.bit_count(), c3.bit_count(), low, single.bit_count(), double.bit_count()


def distances(rows):
    groups = [{tuple(row[j] for j in axes) for row in rows} for axes in SWAPS]
    return [[sum(counts), min(counts), 16*comb(4,d)]
            for d in range(5)
            for counts in [[sum(p.count("1")==d for p in s) for s in groups]]]


def original():
    return tuple(f"{m:08b}"[::-1] for m in proposal("R",812,16,True))


def study():
    seen, floors, qualified = Counter(), Counter(), Counter()
    winners = {}
    def consider(key,rows):
        seen[key] += 1
        c4,c3,low,one,two = metrics(rows)
        if c4 >= 961 and c3 == 448 and low and one >= 48:
            floors[key] += 1
            if two == 96:
                qualified[key] += 1
            rank = two,low,one,c4
            if key not in winners or rank>winners[key][0]:
                winners[key] = rank,rows
    for n,rows in edits():
        consider(f"edit{n}",rows)
    for rows in rotate(original()):
        consider("rotate",rows)
    require(sum(seen[f"edit{i}"] for i in range(3))==16*(1+225+105*225),"edit count")
    return {k:dict(count=v, floor=floors[k], qualified=qualified[k], best=winners.get(k))
            for k,v in seen.items()}


if __name__=="__main__":
    print(pretty(study()),end="")
