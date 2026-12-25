"""QE-W07C. Exact scope: R's eight rows, then four fixed distances in lexical order."""
from functools import lru_cache
from itertools import combinations, product

from quality_engine.contracts import pretty, require
from quality_engine.coverage_design import TABLES
from .coverage_swap import SWAPS, assess

COLUMNS = tuple(combinations(range(8), 4))
UNIT = (1, 2, 4, 8)
TAILS = tuple(f"{i:04b}" for i in range(16))
FIRST = tuple(TABLES["R"].split())


def lead(distance):
    used = {r[:4] for r in FIRST}
    return tuple(p for p in TAILS if p.count("1") == distance and p not in used)


@lru_cache(maxsize=256)
def projection(row):
    """One bit per 4-column pattern, and one per one-error substituted target."""
    dense = 0
    for i, axes in enumerate(COLUMNS):
        assignment = int("".join(row[j] for j in axes), 2)
        dense |= 1 << (16*i + assignment)
    swaps = 0
    for i, axes in enumerate(SWAPS):
        value = int("".join(row[j] for j in axes), 2)
        if value in UNIT:
            swaps |= 1 << (4*i + UNIT.index(value))
    return dense, swaps


def merged(rows):
    c4 = hits = 0
    for row in rows:
        dense, swaps = projection(row)
        c4 |= dense
        hits |= swaps
    return c4, hits


def lowest(hits):
    return min(((hits >> i) & 15).bit_count() for i in range(0,64,4))


def best_completion(prefix, groups, floor):
    """C4 upper bound is the sum of the individual uncovered gains, without overlap."""
    def extend(rows, bits, index, target):
        if index == len(groups):
            return (bits.bit_count(), rows) if bits.bit_count() >= target else None
        bound = bits.bit_count() + sum(max((projection(x)[0] & ~bits).bit_count() for x in group)
                                       for group in groups[index:])
        if bound < target:
            return None
        winner = None
        for row in groups[index]:
            attempt = extend(rows+(row,), bits | projection(row)[0], index+1, target)
            if attempt:
                winner = attempt
                target = attempt[0]+1
        return winner
    return extend(prefix, merged(prefix)[0], 0, floor)


def census():
    q, swaps = merged(FIRST)
    substitutions = [[h+t for t in TAILS] for h in lead(2)]
    completions = [[h+t for t in TAILS] for h in lead(3)]
    require(len(substitutions) == len(completions) == 4, "unexpected R geometry")
    require(all(projection(row)[1] == 0 for g in completions for row in g), "distance error")
    by_minimum = {}
    eligible = above = 0
    finalists = []
    for choices in product(*substitutions):
        dense, extra = merged(choices)
        covered = (dense | q).bit_count()
        hits = swaps | extra
        low = lowest(hits)
        stat = by_minimum.setdefault(str(low),dict(n=0, max_c4=0, max_hits=0))
        stat["n"] += 1
        stat["max_c4"] = max(stat["max_c4"], covered)
        stat["max_hits"] = max(stat["max_hits"], hits.bit_count())
        if covered >= 781:
            above += 1
            if low > 0:
                eligible += 1
                found = best_completion(FIRST+choices, completions, 961)
                if found:
                    finalists.append(((low, hits.bit_count(), covered, found[0]), found[1]))
    result = dict(minima=by_minimum, c4_floor=above, eligible=eligible, extended=len(finalists))
    if finalists:
        score, winner = max(finalists, key=lambda x:x[0])
        result["candidate"] = assess([tuple(map(int,row)) for row in winner])
        result["score"] = score
    return result


def alternatives():
    """Complete up to permutations of the four free columns with a fixed all-zero anchor."""
    heads = [r[:4] for r in FIRST]
    columns = tuple(map("".join,zip(*heads)))
    def paired(x,y):
        return len(set(zip(x,y))) == 4
    # Each of the 127 nonconstant columns must cover all four values with each lead.
    possible = [f"{m:08b}" for m in range(1,128)
                if all(paired(f"{m:08b}", col) for col in columns)]
    rest = {c: {v for v in possible if v > c and paired(v,c)} for c in possible}
    for x in possible:
        for y in sorted(rest[x]):
            for z in sorted(rest[x] & rest[y]):
                for t in sorted(rest[x] & rest[y] & rest[z]):
                    yield tuple(map("".join,zip(*columns,x,y,z,t)))


def check_prefixes():
    seen = 0
    finalists = []
    for rows in alternatives():
        seen += 1
        if merged(rows)[0].bit_count() >= 537:
            finalists.append(rows)

    def free_columns(rows):
        return sorted(map("".join,zip(*(r[4:] for r in rows))))
    return dict(checked=seen, at_floor=len(finalists),
                same_up_to_permutation=all(free_columns(t)==free_columns(FIRST) for t in finalists))


if __name__ == "__main__":
    print(pretty(dict(prefixes=check_prefixes(), extensions=census())),end="")
