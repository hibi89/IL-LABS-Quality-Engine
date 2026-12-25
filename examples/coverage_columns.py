"""Enumerate all sixteen-run tables up to row and trailing-column permutations."""
from itertools import combinations
from functools import lru_cache

from quality_engine.contracts import pretty, require
from .coverage_floor import TAILS
from .coverage_sixteen import metrics
from .coverage_study import proposal

MASK = (1 << 16)-1
LEADS = tuple(int("".join(col)[::-1],2) for col in zip(*TAILS))


def count(*cols):
    groups = [MASK]
    for x in cols:
        groups = [p&q for p in groups for q in (x,x^MASK) if p&q]
    return len(groups)


def substitutions():
    # In the projection with axis j omitted, lead assignments p and p | j
    # coincide. Tail presence must give weight one or two as specified below.
    for x in range(2, MASK, 2):
        low = 4
        total = 0
        for j in (1,2,4,8):
            observed = [(x >> p & 1, x >> (p | j) & 1)
                        for p in range(16) if not p & j]
            if any(1 not in observed[k] for k in (1,2,4)):
                break
            if any(0 not in observed[k] for k in (3,5,6)):
                break
            single = int(1 in observed[0])+sum(0 in observed[k] for k in (1,2,4))
            if single == 0:
                break
            low = min(low,single)
            total += single
        else:
            if all(count(a,b,x)==8 for a,b in combinations(LEADS,2)):
                yield x,low,total


def search():
    options = {x:(low,total) for x,low,total in substitutions()}
    graph = {x: set() for x in options}
    for a,b in combinations(options,2):
        if all(count(h,a,b)==8 for h in LEADS):
            graph[a].add(b)

    @lru_cache(maxsize=None)
    def score(cols):
        return sum(count(*lead,*cols) for lead in combinations(LEADS,4-len(cols)))

    def visit(prefix,remaining):
        if len(prefix)==4:
            yield prefix
            return
        for x in sorted(remaining):
            after = remaining & graph[x]
            if len(after)<3-len(prefix):
                continue
            if all(count(a,b,x)==8 for a,b in combinations(prefix,2)):
                yield from visit(prefix+(x,),after)

    eligible = accepted = 0
    best = None
    for cols in visit((),set(options)):
        total = sum(options[x][1] for x in cols)
        if total<48:
            continue
        eligible += 1
        c4 = 16+sum(score(t) for k in range(1,4) for t in combinations(cols,k))+count(*cols)
        accepted += c4>=961
        rank = c4, min(options[x][0] for x in cols), total
        if best is None or rank>best[0]:
            rows = [head+"".join(str(x>>i&1) for x in cols) for i,head in enumerate(TAILS)]
            require(metrics(rows)==(c4,448,rank[1],total,96),"column and row scores differ")
            best = rank,rows
    return dict(columns=len(options), eligible=eligible, accepted=accepted, best=best)


def supplement(cap):
    prefix = [f"{m:08b}"[::-1] for m in proposal("R",812,cap,True)]
    def rank(row):
        c4,_,minimum,singles,_ = metrics(prefix+[row])
        return minimum,singles,c4
    winner = max((f"{i:08b}" for i in range(256) if f"{i:08b}" not in prefix),key=rank)
    return dict(row=winner,before=metrics(prefix),after=metrics(prefix+[winner]))


if __name__=="__main__":
    print(pretty(dict(exact=search(),extra=[supplement(b) for b in (8,12,16)])),end="")
