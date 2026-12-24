"""Explore two possible block sizes without being told a fault distribution."""
from functools import lru_cache

from .census import Census

MODES = ('confirm','no-geometry','no-spread','no-confirm','no-completion')


def greedy(d, order, prior):
    """Prefer points whose opposite and neighbors have been tested least.

    Opposites and all single-bit changes each have total weight d. Integer
    bitsets store the available tie-breaking ranks in every cost bucket.
    """
    size = 1 << d
    inverse = [0]*size
    for k,m in enumerate(order):
        inverse[m] = k
    weights = [0]*size
    buckets = [(1 << size)-1]+[0]*(2*d)
    terms = [(size-1,d)]+[(1<<i,1) for i in range(d)]

    def consume(m):
        buckets[weights[m]] ^= 1 << inverse[m]
        weights[m] = -1
        for offset,increment in terms:
            q = m ^ offset
            if weights[q] >= 0:
                bit = 1 << inverse[q]
                buckets[weights[q]] ^= bit
                weights[q] += increment
                buckets[weights[q]] |= bit

    for m in prior:
        consume(m)
    for _ in range(size-len(prior)):
        bucket = next(b for b in buckets if b)
        candidate = order[(bucket & -bucket).bit_length()-1]
        yield candidate
        consume(candidate)


@lru_cache(maxsize=512)
def _small(d, order, prefix):
    return tuple(greedy(d,order,prefix))


class Confirmation(Census):
    designs = MODES
    project_extra = False

    def __init__(self,*args):
        super().__init__(*args)
        self.single_at = self.single_block = self.chosen = None
        self.streams = {}

    def _spread(self, i, records):
        if self.mode=='no-geometry':
            return i,None,'spread'
        if i not in self.streams:
            order = self.propose(self.d,'projection',self.seed+i,self.size)
            prefix = tuple(records[i])
            self.streams[i] = (iter(_small(self.d,order,prefix)) if self.d<=8
                               else greedy(self.d,order,prefix))
        return i,next(self.streams[i]),'spread'

    def _pick(self, records):
        if self.empty_at is None:
            return super()._pick(records)
        opened = [i for i in range(self.n) if not self.counts[i] and len(records[i])<self.size]
        # A completed singleton is evidence against a uniform two-hit model.
        # Direct observations of a pair take precedence in heterogeneous cases.
        if self.single_at is not None and self.repeat_at is None:
            return (opened[0],None,'scan') if opened else None
        singles = [i for i in self.first if self.counts[i]==1 and len(records[i])<self.size]
        for i in singles:
            if i not in self.audit:
                self.audit[i] = self._contrasts(i)
            for target,kind in self.audit[i]:
                if target not in records[i]:
                    return i,target,kind
                self.reused += 1
        if self.repeat_at is not None:
            if singles and self.mode!='no-completion':
                return singles[0],None,'finish'
        elif self.mode!='no-confirm' and len(singles)>=2:
            if self.chosen is None:
                self.chosen = max(singles,key=lambda j:len(records[j]))
            if self.chosen in singles:
                return self.chosen,None,'confirm'
        if opened:
            j = opened[0] if self.mode=='no-spread' else min(opened,key=lambda j:len(records[j]))
            return self._spread(j,records)
        return None

    def update(self,j,mask,status,records,step,checking):
        if (not self.stop and self.single_at is None and len(records[j])==self.size
                and self.supports(j) and ((self.terminal(status) and self.counts[j]==1) or
                     (status.startswith('error:') and self.counts[j]==0))):
            self.single_at,self.single_block = step,j
        return super().update(j,mask,status,records,step,checking)

    def summary(self):
        return dict(super().summary(),single_at=self.single_at,single_block=self.single_block,
                    chosen=self.chosen,paid_confirm=self.paid['confirm'])


class Eligible(Confirmation):
    """Explicitly declared, final rejections affect eligibility, never the verdict."""
    designs = ('eligible','isolate')
    allow_rejection = True

    def __init__(self,n,*args):
        super().__init__(n,*args)
        self.rejections = [0]*n
        self.accepted = [0]*n

    def update(self,j,mask,status,records,step,checking):
        self.rejections[j] += int(status=='rejected')
        self.accepted[j] += int(status=='ok')
        return super().update(j,mask,status,records,step,checking)

    def supports(self,j):
        # Called only after the entire block has been observed.
        return self.accepted[j]>0 and (self.mode!='isolate' or not self.rejections[j])

    def summary(self):
        def excluded(j):
            return None if j is None else self.rejections[j]
        return dict(super().summary(),rejected=sum(self.rejections),
                    empty_rejected=excluded(self.clean),single_rejected=excluded(self.single_block),
                    fully_rejected=sum(r==self.size for r in self.rejections))
