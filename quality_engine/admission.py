"""Reorder untested candidates under an explicitly provisional input-domain hypothesis."""
from .projections import PairConstraint
from .confirmation import Eligible, _small, greedy


class Constraint:
    """A valid input may have to match some fixed binary coordinates.

    Every required coordinate must be constant over the observed accepted masks.
    A rejection differing on just one such coordinate forces that coordinate in
    every consistent conjunction. An empty difference refutes the whole class.
    """
    def __init__(self,d):
        self.anchor = None
        self.constants = (1<<d)-1
        self.rejections = []
        self.forced = 0
        self.refuted = False
        self.learned = False

    def _evidence(self,mask):
        delta = (self.anchor^mask)&self.constants
        if not delta:
            self.refuted = True
            self.forced = 0
        elif not delta&(delta-1):
            self.forced |= delta
            self.learned = True

    def observe(self,mask,status):
        if self.refuted:
            return
        if status=='rejected':
            self.rejections.append(mask)
            if self.anchor is not None:
                self._evidence(mask)
        elif status=='ok':
            if self.anchor is None:
                self.anchor = mask
            else:
                diff = (self.anchor^mask)&self.constants
                if not diff:
                    return
                self.constants ^= diff
            for other in self.rejections:
                self._evidence(other)
                if self.refuted:
                    break

    def condition(self,all_constants=False):
        if self.refuted or not self.rejections or self.anchor is None:
            return 0,0
        bits = self.constants if all_constants else self.forced
        return bits,self.anchor&bits


class Admission(Eligible):
    legacy = ('admission','rank-spread','rank-finish','rank-all')
    projected = ('pairs','pairs-positive','pairs-first','pairs-spread')
    designs = legacy+projected

    def __init__(self,n,d,*args):
        super().__init__(n,d,*args)
        self.pairs = self.mode in self.projected
        cls = PairConstraint if self.pairs else Constraint
        self.constraints = [cls(d) for _ in range(n)]
        self.deferred = [0]*n
        self.sources = {}
        self.ranked = {}
        self.first_open = {}
        self.preferred = self.promotions = self.promoted_rejections = 0
        self.promoting = False

    def _condition(self,j):
        if self.pairs:
            return self.constraints[j].condition(first=self.mode=='pairs-first',
                                                 positive=self.mode=='pairs-positive')
        return self.constraints[j].condition(self.mode=='rank-all')

    def _priority(self,m,key):
        bits,value = key
        if self.pairs:
            bit = 1<<m
            return 1 if bits&bit else -1 if value&bit else 0
        return int(m&bits!=value)

    def _front(self,j,order,k,key):
        # Positive ordering is a separate comparison. Unknown masks remain ahead
        # of predicted rejections, even if there is no predicted acceptance.
        candidates = (-1,0) if self.pairs and key[1] else (0,)
        prefix = None
        for tier in candidates:
            target = next((m for m in order[k:] if self._priority(m,key)==tier),None)
            if target is None and len(order)<self.size:
                if prefix is None:
                    prefix = set(order[:k])
                proposal = self.propose(self.d,'projection',self.seed+j,self.size)
                target = next((m for m in proposal if m not in prefix and
                               self._priority(m,key)==tier),None)
            if target is not None:
                return target
        return None

    def _spread(self,i,records):
        if self.mode=='rank-finish':
            return super()._spread(i,records)
        if i not in self.sources:
            order = self.propose(self.d,'projection',self.seed+i,self.size)
            prefix = tuple(records[i])
            self.sources[i] = (_small(self.d,order,prefix) if self.d<=8
                               else tuple(greedy(self.d,order,prefix)))
            self.first_open[i] = 0
        key = self._condition(i)
        if i not in self.ranked or self.ranked[i][0]!=key:
            source = self.sources[i]
            queue = sorted(source,key=lambda m:self._priority(m,key)) if key[0] else source
            self.ranked[i] = key,iter(queue)
        target = next(m for m in self.ranked[i][1] if m not in records[i])
        return i,target,'spread'

    def prepare(self,j,order,k):
        block,mask,kind = self.pending
        key = self._condition(j)
        changed = ranked = False
        if key[0] and kind=='spread' and self.mode!='rank-finish':
            source = self.sources[j]
            seen = set(order[:k])
            while source[self.first_open[j]] in seen:
                self.first_open[j] += 1
            changed = mask!=source[self.first_open[j]]
            ranked = self._priority(mask,key)<=0
        elif (key[0] and kind in ('scan','confirm','finish')
              and self.mode not in ('rank-spread','pairs-spread')):
            # Keep direct opposite and neighbor contrasts, including predicted rejections.
            target = self._front(j,order,k,key)
            if target is not None:
                ranked = True
                changed = target!=order[k]
                self.pending = block,target,kind
        if self.pairs and ranked:
            self.deferred[j] |= key[0] & ~self.constraints[j].seen
        self.preferred += int(ranked)
        self.promoting = changed
        self.promotions += int(changed)
        super().prepare(j,order,k)

    def update(self,j,mask,status,records,step,checking):
        if self.promoting:
            self.promoted_rejections += int(status=='rejected')
            self.promoting = False
        if not self.stop:
            self.constraints[j].observe(mask,status)
        return super().update(j,mask,status,records,step,checking)

    def summary(self):
        rules = self.constraints
        extras = {}
        if self.pairs:
            # Include every mask ever placed in the last tier. The evaluator can
            # check these after the search, even if the model was later refuted.
            extras = dict(deferred_masks=[hex(bits) for bits in self.deferred],
                          deferred_count=sum(bits.bit_count() for bits in self.deferred))
        return dict(super().summary(),**extras,learned=sum(c.learned for c in rules),
                    refuted=sum(c.refuted for c in rules),
                    withdrawn=sum(c.learned and c.refuted for c in rules),
                    preferred=self.preferred,promotions=self.promotions,
                    promoted_rejections=self.promoted_rejections)
