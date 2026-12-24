"""Offline transfer from matched historical traces. No application fields retained."""
from collections import Counter
from math import isfinite
from .adaptive import ARMS, _Pool, _patterns, adaptive, signature

STRATEGIES = (*ARMS, 'holes')


def learn(cubes, trace):
    """Replay completed observations, retaining only per-strategy sufficient statistics."""
    d = len(cubes[0]['changes']) if cubes else 0
    if not 2 <= d <= 8 or len(cubes) > 500 or any(
        len(b['changes']) != d or any(len(b[k]) != 1 << d for k in ('values','status','alerts'))
        for b in cubes
    ):
        raise ValueError('invalid history')
    pools = [_Pool(d, j) for j in range(len(cubes))]
    counts, totals = Counter(), Counter()
    for j, m, arm, status, flags in trace:
        if (type(j) is not int or not 0 <= j < len(cubes) or type(m) is not int
                or not 0 <= m < 1 << d or m in pools[j].seen
                or arm not in (*STRATEGIES, 'control', 'reduce')):
            raise ValueError('invalid trace')
        block, pool = cubes[j], pools[j]
        if status != block['status'][m] or sorted(flags) != sorted(block['alerts'][m]):
            raise ValueError('trace disagrees with history')
        # Reward new assignment coverage and distinct outputs, never unconfirmed alerts.
        triple, four = _patterns(d)[m], pool.other[m]
        gain = (triple & ~pool.covered).bit_count()/triple.bit_count()
        gain4 = (four & ~pool.four).bit_count()/four.bit_count()
        summary = signature(block['values'][m])
        novel = status == 'ok' and summary not in pool.fresh
        pool.update(m, status, (), summary, triple)
        if arm in STRATEGIES:
            counts[arm] += 1
            totals[arm] += .35*gain + .35*gain4 + .30*novel
    return dict(version=1, dimension=d, stats={a:[counts[a], totals[a]] for a in STRATEGIES})


def prior(histories, dimension):
    """Equal weight per source product, pooled across its runs. Shrink sparse arms."""
    products = []
    for runs in histories:
        counts, sums = Counter(), Counter()
        for run in runs:
            if run['version'] != 1 or set(run['stats']) != set(STRATEGIES):
                raise ValueError('unsupported profile')
            if run['dimension'] != dimension:
                continue
            for a, (n, value) in run['stats'].items():
                if (type(n) is not int or not 0 <= n <= 8192 or type(value) not in (float,int)
                        or not isfinite(value) or not 0 <= value <= n):
                    raise ValueError('invalid aggregate')
                counts[a] += n
                sums[a] += value
        if counts.total():
            mean = sums.total()/counts.total()
            products.append({a:(sums[a]-counts[a]*mean)/(counts[a]+8) for a in STRATEGIES})
    return {a:sum(p[a] for p in products)/len(products) for a in STRATEGIES} if products else {}


def transfer(run, rows, histories, count=10, dimension=6, seed=0, budget=None):
    """Use frozen source summaries before the first target call, then adapt online."""
    bias = prior(histories, dimension)
    result = adaptive(run, rows, count, dimension, seed, budget, bias=bias)
    result['initial_bias'] = bias
    return result
