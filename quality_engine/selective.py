"""Selective transfer for deterministic local callbacks. All trials count."""
from collections import Counter
from math import isclose, isfinite
from .adaptive import adaptive, schedule, _patterns
from .explore import number, _day
from .transfer import learn, prior


def fingerprint(designs):
    """Normalized mix of proposed input types, independent of names and outputs."""
    def kind(x):
        if type(x) is bool:
            return 0
        if _day(x):
            return 1
        if number(x) is not None:
            return 2
        return 3 if x else 4
    counts = Counter(kind(v) for b in designs for v in b['changes'].values())
    if not counts:
        raise ValueError('empty design')
    return [counts[i]/counts.total() for i in range(5)]


def profile(cubes, trace):
    return dict(shape=fingerprint(cubes), history=learn(cubes, trace))


def match(products, designs, d):
    target = fingerprint(designs)
    scores, candidates = [], []
    for product in products:
        runs = [r for r in product if r['history']['dimension'] == d]
        bias = prior([[r['history'] for r in runs]], d)
        for r in runs:
            x = r['shape']
            if len(x) != 5 or not all(isfinite(t) and 0 <= t <= 1 for t in x) or not isclose(sum(x), 1):
                raise ValueError('invalid type frequencies')
        score = 0.
        if bias:
            shape = [sum(col)/len(runs) for col in zip(*(r['shape'] for r in runs))]
            score = sum(min(x,y) for x,y in zip(shape,target))
        scores.append(score)
        candidates.append(bias)
    best = max(scores, default=0.)
    return scores, (scores.index(best) if best > 0 else None), candidates


def _utility(trace, cache, d):
    # An observed exception, a new output category and coverage are proxies.
    failures, fresh = set(), set()
    covered = Counter()
    for j,m,_,s,_ in trace:
        if s.startswith('error:'):
            failures.add((j,s))
        if s == 'ok':
            fresh.add((j,cache[j,m][2]))
        for width in (3,4):
            covered[j,width] |= _patterns(d,width)[m]
    gain = sum(bits.bit_count()/_patterns(d,w)[0].bit_count()
               for (_,w),bits in covered.items())
    return (len(failures), len(fresh) + .5*gain)


def screen(observe, designs, d, budget, seed, products):
    n = len(designs)
    if budget is None:
        budget = min(8192,n*min(1<<d,2+d+d*(d-1)//2))
    if (type(d) is not int or not 2 <= d <= 8 or not 1 <= n <= 500
            or type(budget) is not int or not 1 <= budget <= min(8192,n*(1<<d))
            or any(len(b['changes']) != d for b in designs)):
        raise ValueError('invalid screening design')
    scores, idx, candidates = match(products, designs, d)
    decision = dict(similarity=scores, candidate=idx, applied=False, pilot_calls=0)
    # Matched blocks and seed. Two pilots together cannot exceed the call cap.
    blocks = min(max(1,n//4),budget//24)
    trials = blocks*min(8,1<<d)
    cache, prefix, bias = {}, [], {}
    def cached(j,m):
        if (j,m) not in cache:
            status,flags,out = observe(j,m)
            cache[j,m] = status,tuple(flags),out
        return cache[j,m]
    if idx is not None and blocks and any(candidates[idx].values()):
        utilities = []
        seen = set()
        for weights in ({}, candidates[idx]):
            trace = schedule(cached,blocks,d,trials,seed,bias=weights)['trace']
            utilities.append(_utility(trace,cache,d))
            for j,m,arm,*_ in trace:
                if (j,m) not in seen:
                    prefix.append((j,m,arm))
                    seen.add((j,m))
        decision.update(pilot_calls=len(prefix), per_policy=trials, utilities=utilities)
        if utilities[1] > utilities[0]:
            decision['applied'] = True
            bias = candidates[idx]
    result = schedule(cached,n,d,budget,seed,bias=bias,_prefix=prefix)
    result['decision'] = decision
    return result


def selective(run, rows, products, count=10, dimension=6, seed=0, budget=None):
    def policy(observe,designs,d,limit,key):
        return screen(observe,designs,d,limit,key,products)
    return adaptive(run,rows,count,dimension,seed,budget,_policy=policy)
