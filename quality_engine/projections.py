"""Partial Boolean truth tables over all axis pairs, using only completed calls."""
from functools import lru_cache
from itertools import combinations

from .contracts import require


@lru_cache(maxsize=11)
def _cells(d):
    # Each pair has four cells. A cell is the bit set of all masks mapping to it.
    result = []
    for a,b in combinations(range(d),2):
        bits = (1<<a)|(1<<b)
        cells = dict.fromkeys((0,1<<a,1<<b,bits),0)
        for mask in range(1<<d):
            cells[mask&bits] |= 1<<mask
        result.append((bits,cells))
    return tuple(result)


class PairConstraint:
    """Each surviving projection represents all completions of its unknown cells.

    Rejected and accepted masks are recorded separately. An exception supplies
    neither. No inferred status can serve as an observation or cancel a call.
    """
    def __init__(self,d):
        require(type(d) is int and 2<=d<=12,'expected 2..12 axes')
        self.size = 1<<d
        self.full = (1<<self.size)-1
        self.active = [(bits,cells,0,0) for bits,cells in _cells(d)]
        self.seen = self.accepted = self.rejected = 0
        self.refuted = self.learned = False

    def observe(self,mask,status):
        require(type(mask) is int and 0<=mask<self.size,'invalid mask')
        bit = 1<<mask
        self.seen |= bit
        if self.refuted or status not in ('ok','rejected'):
            return
        active = []
        accepted = rejected = self.full
        ok = status=='ok'
        for bits,cells,yes,no in self.active:
            if (no if ok else yes)&bit:
                continue
            cell = cells[mask&bits]
            if ok:
                yes |= cell
            else:
                no |= cell
            active.append((bits,cells,yes,no))
            accepted &= yes
            rejected &= no
        self.active = active
        if not active:
            self.refuted = True
            self.accepted = self.rejected = 0
        else:
            self.accepted,self.rejected = accepted,rejected
            if accepted and (rejected & ~self.seen):
                self.learned = True

    def condition(self,*,first=False,positive=False):
        if not self.accepted or not self.rejected:
            return 0,0
        if first:
            _,_,yes,no = self.active[0]
        else:
            yes,no = self.accepted,self.rejected
        return no,(yes if positive else 0)
