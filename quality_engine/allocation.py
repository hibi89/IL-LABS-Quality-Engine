"""Cost-aware exploration with bounded memory, no oracle or product knowledge."""
from collections import Counter, deque
from math import log, sqrt

from .adaptive import _Pool, _patterns, adaptive, schedule
from .contracts import number
from .transfer import STRATEGIES


class Window:
    """One feedback item per completed observation. Stale arms are explored again."""

    def __init__(self, arms, window=40, *, density=False):
        self.density = density
        self.arms = tuple(arms)
        if (not self.arms or len(set(self.arms)) != len(self.arms)
                or window is not None and (type(window) is not int or window < len(self.arms))):
            raise ValueError('invalid window')
        self.history = deque(maxlen=window)
        self.count = Counter()
        self.reward = Counter()
        self.cost = Counter()

    def update(self, arm, reward, cost):
        if arm not in self.arms:
            raise ValueError('unknown arm')
        number(reward, 0, 1)
        number(cost, 1e-9, 1e9)
        if len(self.history) == self.history.maxlen:
            a, r, c = self.history.popleft()
            self.count[a] -= 1
            self.reward[a] -= r
            self.cost[a] -= c
            if not self.count[a]:
                self.cost[a] = self.reward[a] = 0.
        self.history.append((arm, reward, cost))
        self.count[arm] += 1
        self.reward[arm] += reward
        self.cost[arm] += cost

    def score(self, arm):
        n = self.count[arm]
        if not n:
            return float('inf')
        # Optimistic return per unit cost in the current window.
        if self.density:
            return self.reward[arm]/self.cost[arm] + .45*sqrt(log(2+len(self.history))/n)
        return (self.reward[arm] + .45*sqrt(n*log(2+len(self.history)))) / self.cost[arm]

    def choose(self):
        return max(self.arms, key=self.score)


def allocate(observe, n, d, budget, seed=0, *, window=40, reclaim=True, cost=None,
             bias=None, coverage=True, density=False):
    """Hard call cap. Optional cost(j,m,status) reports relative work after each call."""
    if (type(n) is not int or not 1 <= n <= 500 or type(d) is not int or not 2 <= d <= 8
            or type(budget) is not int or not 1 <= budget <= min(8192, n*(1 << d))):
        raise ValueError('invalid allocation design')
    weights = dict(bias or {})
    for arm, value in weights.items():
        if arm not in STRATEGIES:
            raise ValueError('unknown arm')
        number(value, -1, 1)
    agent = Window(STRATEGIES, window, density=density)
    pools = [_Pool(d, seed+i) for i in range(n)]
    patterns = _patterns(d)
    prefix, cache, costs, first = [], {}, [], {}
    expenses, assignments = Counter(), Counter()
    for step in range(budget):
        def priority(i):
            # Reserve follow-up for blocks with exceptions, but spend most on
            # blocks still being screened. A clean block can never starve.
            discount = 4 if reclaim and i in first else 1
            return (len(pools[i].seen)*discount, expenses[i], i)
        j = min((i for i,p in enumerate(pools) if len(p.seen) < (1 << d)), key=priority)
        pool = pools[j]

        def gain(m):
            return ((patterns[m] & ~pool.covered).bit_count()/patterns[m].bit_count()
                    + (pool.other[m] & ~pool.four).bit_count()/pool.other[m].bit_count())/2

        proposals = {}
        for arm, queue in pool.order.items():
            while queue[0] in pool.seen:
                queue.popleft()
            proposals[arm] = queue[0]
        proposals['holes'] = max((m for m in pool.order['rotation'] if m not in pool.seen),
                                 key=gain)
        def rank(a):
            prior = weights.get(a, 0)/(1+assignments[a]/12)
            immediate = gain(proposals[a]) if coverage else 0.
            return (agent.score(a)+immediate+prior, immediate, -assignments[a])
        arm = max(proposals, key=rank)
        m = proposals[arm]
        status, flags, summary = observe(j, m)
        flags = tuple(flags)
        units = cost(j, m, status) if cost is not None else 1
        number(units, 1e-9, 1e9)
        novel = status == 'ok' and summary not in pool.fresh
        new_error = status.startswith('error:') and status not in pool.alerts
        if new_error:
            first.setdefault(j, step+1)
        reward = .45*gain(m) + .2*novel + .35*new_error
        agent.update(arm, reward, units)
        assignments[arm] += 1
        expenses[j] += units
        costs.append(units)
        pool.update(m, status, flags, summary, patterns[m])
        cache[j, m] = status, flags, summary
        prefix.append((j, m, arm))
    # Use the same witness and trace semantics as stage 7 without any new calls.
    result = schedule(lambda j,m:cache[j,m], n, d, budget, seed, _prefix=prefix)
    result.update(costs=costs, units=sum(costs), first_errors=first,
                  policy=dict(window=window, reclaim=reclaim, coverage=coverage, density=density))
    return result


def dynamic(run, rows, count=10, dimension=6, seed=0, budget=None, **options):
    def policy(observe, designs, d, limit, key):
        n = len(designs)
        if limit is None:
            limit = min(8192, n*min(1 << d, 2+d+d*(d-1)//2))
        return allocate(observe, n, d, limit, key, **options)
    return adaptive(run, rows, count, dimension, seed, budget, _policy=policy)
