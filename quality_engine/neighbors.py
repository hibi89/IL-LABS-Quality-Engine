"""Optional test of whether an observed failure extends to adjacent inputs."""
from random import Random


class Neighborhood:
    """A scheduling heuristic only. Absence of nearby failures is not a diagnosis."""
    def __init__(self,n,d,budget,seed,width,floor):
        if type(width) is not int or not 0<=width<=d or floor is None:
            raise ValueError('neighborhood needs a sweep and 0..d neighbors')
        self.state = 'waiting' if budget>=12*n and n>=2 else 'small'
        self.changes = None
        self.probes = []
        self.origins = {}
        self.width,self.floor = width,floor
        self.seed,self.d = seed,d
        self.calls = self.reused = 0

    def next_block(self):
        return self.probes[-1][0] if self.probes else None

    def prepare(self,j,order,k):
        if self.probes:
            block,mask = self.probes.pop()
            if j!=block or mask in order[:k]:
                raise RuntimeError('inconsistent neighbor queue')
            if mask in order:
                order.remove(mask)
            order.insert(k,mask)
            self.calls += 1

    def update(self,j,m,status,records,multiple,step,*,declared_rejection=False):
        if self.state not in ('waiting','checking','concentrate'):
            return False
        before = self.state
        if multiple or status.startswith('error:') and j in self.origins:
            self.state = 'repeated'
        elif status.startswith('error:'):
            self.origins[j] = m
        elif status!='ok' and not (declared_rejection and status=='rejected'):
            self.state = 'unavailable'
        if self.state in ('unavailable','repeated'):
            self.probes.clear()
        if self.state=='waiting' and len(self.origins)>=2 and all(
                i in self.origins or len(seen)>=self.floor for i,seen in enumerate(records)):
            self.state = 'checking'
            for i,origin in list(self.origins.items())[:2]:
                axes = Random(self.seed+7919*(i+1)).sample(range(self.d),self.width)
                for bit in axes:
                    other = origin^(1<<bit)
                    if other in records[i]:
                        self.reused += 1
                    else:
                        self.probes.append((i,other))
            self.probes.reverse()
        if self.state=='checking' and not self.probes:
            self.state = 'concentrate'
            self.changes = step
        # During checks the next requested block or mask can change each time.
        return before!=self.state or self.state=='checking'

    def summary(self):
        return dict(reason=self.state,switched_at=self.changes,probes=self.calls,reused=self.reused)

class SecondLook:
    """One paid contrast per first error, optionally reweight low-incidence observations.

    The callback only supplies observable status. No fault label or distance model
    is available. A scheduled contrast on the final step remains unexecuted.
    """
    def __init__(self, n, d, seed, mode):
        if mode not in ('close', 'unrelated', 'opposite', 'revisit', 'combined', 'witness', 'bounded'):
            raise ValueError('unknown second-look mode')
        self.n, self.d, self.seed, self.mode = n, d, seed, mode
        self.counts = {}
        self.extra = {}
        self.pending = None
        self.active = False
        self.calls = self.reused = self.weighted = self.windows = 0

    def promote(self, j):
        return (self.active and self.counts.get(j) == 1 and
                (self.mode!='bounded' or self.extra.get(j,0)<self.d))

    def prepare(self, j, order, k, guard):
        if self.pending is None:
            guard.prepare(j, order, k)
            if self.promote(j):
                self.weighted += 1
                self.extra[j] = self.extra.get(j,0)+1
            return
        block, mask = self.pending
        if j != block or mask in order[:k]:
            raise RuntimeError('inconsistent first-hit contrast')
        # A simultaneous neighborhood test must not spend a second call.
        if self.pending in guard.probes:
            guard.probes.remove(self.pending)
        if mask in order:
            order.remove(mask)
        order.insert(k, mask)
        self.pending = None
        self.calls += 1

    def update(self, j, mask, status, seen, step):
        if status.startswith('error:'):
            self.counts[j] = self.counts.get(j, 0) + 1
            if self.counts[j] == 1 and self.mode != 'revisit':
                rng = Random(self.seed + 17011 * (j + 1))
                if self.mode == 'close':
                    offset = 1 << rng.randrange(self.d)
                elif self.mode == 'unrelated':
                    offset = rng.randrange(1, 1 << self.d)
                else:
                    offset = (1 << self.d) - 1
                other = mask ^ offset
                if other in seen:
                    self.reused += 1
                else:
                    self.pending = (j, other)
        before = self.active
        if (self.mode in ('revisit', 'combined', 'witness', 'bounded') and step >= 8*self.n
                and step % (4*self.n) == 0):
            self.active = 0 < 4*len(self.counts)*(1 << self.d) < 3*step
            if self.mode=='witness' and all(x<2 for x in self.counts.values()):
                self.active = False
            if self.mode=='bounded' and not any(map(self.promote,self.counts)):
                self.active = False
            self.windows += int(self.active)
        elif self.mode=='bounded' and self.active and not any(map(self.promote,self.counts)):
            self.active = False
        return self.pending is not None or self.active != before

    def summary(self):
        return dict(contrast=self.mode, contrast_calls=self.calls,
                    contrast_reused=self.reused, contrast_pending=int(self.pending is not None),
                    weighted=self.weighted, windows=self.windows)
