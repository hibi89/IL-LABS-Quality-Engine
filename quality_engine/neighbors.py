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

    def update(self,j,m,status,records,multiple,step):
        if self.state not in ('waiting','checking','concentrate'):
            return False
        before = self.state
        if multiple or status.startswith('error:') and j in self.origins:
            self.state = 'repeated'
        elif status.startswith('error:'):
            self.origins[j] = m
        elif status!='ok':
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
