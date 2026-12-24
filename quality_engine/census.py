"""Paid search for a second failure after a completely observed clean block.

The rule only schedules observations. A clean block says nothing about the
unobserved rows of another block. Two responses need not be distinct causes.
"""
from collections import Counter
from random import Random

MODES = ('census', 'without-empty', 'without-cover', 'without-audit',
         'without-finish', 'census-only')


class Census:
    designs = MODES
    project_extra = True
    allow_rejection = False

    def __init__(self, n, d, budget, seed, mode, propose):
        if mode not in self.designs:
            raise ValueError('unknown census design')
        self.mode, self.n, self.d, self.seed = mode, n, d, seed
        self.size = 1 << d
        self.propose = propose
        self.counts = Counter()
        self.first = {}
        self.audit = {}
        self.paid = Counter()
        self.pending = None
        self.clean = self.empty_at = self.repeat_at = self.stop_at = None
        self.stop = 'small' if budget < 12*n or n < 2 else None
        self.reused = 0

    def _contrasts(self, j):
        origin = self.first[j]
        axes = Random(self.seed + 32452843*(j+1)).sample(range(self.d), self.d)
        yield origin ^ (self.size-1), 'opposite'
        for axis in axes:
            yield origin ^ (1 << axis), 'adjacent'
        if self.project_extra and self.mode != 'without-cover':
            for mask in self.propose(self.d, 'projection', self.seed + 49979687*(j+1),
                                     min(8, self.size)):
                yield mask, 'cover'

    def _pick(self, records):
        open_blocks = [i for i in range(self.n)
                       if not self.counts[i] and len(records[i]) < self.size]
        shortest = min(open_blocks, key=lambda i: len(records[i]), default=None)
        if shortest is not None and len(records[shortest]) < 8:
            return None
        enabled = self.empty_at is not None or self.mode == 'without-empty'
        if enabled and self.mode != 'census-only':
            singles = [i for i in self.first
                       if self.counts[i] == 1 and len(records[i]) < self.size]
            if self.mode != 'without-audit':
                for i in singles:
                    if i not in self.audit:
                        self.audit[i] = self._contrasts(i)
                    for target, kind in self.audit[i]:
                        if target not in records[i]:
                            return i, target, kind
                        self.reused += 1
            if self.repeat_at is not None:
                if singles and self.mode != 'without-finish':
                    return singles[0], None, 'finish'
                if shortest is not None:
                    return shortest, None, 'spread'
        if open_blocks:
            return open_blocks[0], None, 'scan'
        return None

    def prepare(self, j, order, k):
        block, mask, kind = self.pending
        if block != j or mask in order[:k]:
            raise RuntimeError('invalid census queue')
        if mask is not None:
            if mask in order:
                order.remove(mask)
            order.insert(k, mask)
        self.paid[kind] += 1

    def terminal(self, status):
        return status=='ok' or (self.allow_rejection and status=='rejected')

    def supports(self, j):
        return True

    def update(self, j, mask, status, records, step, checking):
        """Called after paying. A proposal on the last step costs nothing."""
        before = self.pending
        self.pending = None
        if self.stop:
            return False
        if status.startswith('error:'):
            self.first.setdefault(j, mask)
            self.counts[j] += 1
            if self.counts[j] == 2 and self.repeat_at is None:
                self.repeat_at = step
            if self.counts[j] == 3:
                self.stop = 'broad'
        elif not self.terminal(status):
            self.stop = 'unavailable'
        elif (self.empty_at is None and not self.counts[j]
              and len(records[j]) == self.size and self.supports(j)):
            self.clean, self.empty_at = j, step
        if self.stop:
            self.stop_at = step
        elif not checking and step >= 8*self.n:
            self.pending = self._pick(records)
        return before is not None or self.pending is not None

    def summary(self):
        return dict(census=self.mode, clean_block=self.clean, empty_at=self.empty_at,
                    repeat_at=self.repeat_at, census_stop=self.stop,
                    census_stop_at=self.stop_at, census_reused=self.reused,
                    census_pending=bool(self.pending), **{
                        'paid_'+name: self.paid[name]
                        for name in ('scan','opposite','adjacent','cover','finish','spread')})
