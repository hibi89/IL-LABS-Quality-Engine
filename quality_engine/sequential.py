"""Opt-in matched pilot. Only observations already paid for may affect the choice."""
from math import comb, log, log2, sqrt
from random import Random

from .adaptive import adaptive, schedule
from .selective import match, _utility

RULES = ('value', 'likelihood', 'posterior', 'information', 'bandit', 'fixed')


def _entropy(p):
    return -p*log2(p) - (1-p)*log2(1-p)


def decide(wins, losses, ties, remaining, cost, rule='value'):
    """Binary non-tied block wins. These are proxy decisions, not defect probabilities."""
    if (rule not in RULES or any(type(x) is not int or x < 0 for x in
                                 (wins, losses, ties, remaining, cost))
            or not cost or wins+losses+ties > 500):
        raise ValueError('invalid pilot statistics')
    a, b = wins+1, losses+1
    n = a+b
    p = a/n
    # Beta(a,b) mass above 1/2 via the integer binomial tail.
    confidence = sum(comb(n-1, k) for k in range(a)) / (1 << (n-1))
    info = (_entropy(p) - p*_entropy((a+1)/(n+1)) - (1-p)*_entropy(a/(n+1)))
    # Additional attainable utility (perfect-information upper estimate using
    # posterior s.d.), discounted by how often these two policies disagree.
    novelty = (n-1)/(n+ties)
    value = remaining * sqrt(p*(1-p)/(n+1)) * novelty
    odds = (wins-losses)*log(.7/.3)
    margin = sqrt(log(n)/(2*(n-2))) if n > 2 else 1.
    lead = max(confidence, 1-confidence)
    stop = {
        'fixed': False,
        'value': value <= cost or lead >= .95,
        'likelihood': abs(odds) >= log(19),
        'posterior': lead >= .95,
        'information': remaining*info*novelty <= cost*.2,
        'bandit': abs(p-.5) > margin,
    }[rule]
    use = {'likelihood': odds >= log(19), 'bandit': p-margin > .5,
           'fixed': wins > losses}.get(rule, confidence >= .9)
    return dict(confidence=confidence, information=info, value=value,
                stop=stop, applied=use, wins=wins, losses=losses, ties=ties)


def sequential_screen(observe, designs, d, budget, seed, products, *,
                      rule='value', spread=True, early=True, compare=None):
    n = len(designs)
    if (type(d) is not int or not 2 <= d <= 8 or not 1 <= n <= 500
            or any(len(b['changes']) != d for b in designs) or rule not in RULES):
        raise ValueError('invalid pilot design')
    if budget is None:
        budget = min(8192, n*min(1 << d, 2+d+d*(d-1)//2))
    if type(budget) is not int or not 1 <= budget <= min(8192, n*(1 << d)):
        raise ValueError('invalid screening budget')
    scores, idx, choices = match(products, designs, d)
    candidate = choices[idx] if idx is not None else {}
    decision = dict(rule=rule, similarity=scores, candidate=idx, applied=False,
                    pilot_calls=0, steps=[], reason='no_match')
    cache, prefix, included = {}, [], set()
    width = min(6, 1 << d)
    cost = 2*width
    indices = list(range(n))
    if spread:
        Random(seed).shuffle(indices)
    wins = losses = ties = 0
    if any(candidate.values()):
        decision['reason'] = 'opportunity_cost'
        for j in indices:
            if budget < 10*n or len(prefix)+cost > budget//4:
                break
            estimate = decide(wins, losses, ties, budget-len(prefix), cost, rule)
            if early and estimate['stop']:
                decision['reason'] = 'early_stop'
                break
            utilities = []
            for weights in ({}, candidate):
                def local(_, m):
                    if (j, m) not in cache:
                        status, flags, sig = (observe if compare is None else compare)(j, m)
                        cache[j, m] = status, tuple(flags), sig
                    return cache[j, m]
                trial = schedule(local, 1, d, width, seed+j, bias=weights)
                trace = [(j, *row[1:]) for row in trial['trace']]
                utilities.append(_utility(trace, cache, d))
                for _, m, arm, *_ in trace:
                    if (j, m) not in included:
                        prefix.append((j, m, arm))
                        included.add((j, m))
            if any(cache[j, m][0] == 'unstable' for m in range(1 << d) if (j, m) in cache):
                decision.update(reason='unstable', applied=False)
                break
            # Small rounding changes in legacy coverage sums must not break ties.
            cold, warm = [(e, round(g, 10)) for e, g in utilities]
            wins += warm > cold
            losses += warm < cold
            ties += warm == cold
            state = decide(wins, losses, ties, budget-len(prefix), cost, rule)
            decision['steps'].append(dict(block=j, calls=len(prefix), **state))
            decision.update(applied=state['applied'], reason='limit')
    decision['pilot_calls'] = len(prefix)
    def replay(j, m):
        if (j, m) in cache:
            return cache[j, m]
        return observe(j, m)
    result = schedule(replay, n, d, budget, seed,
                      bias=candidate if decision['applied'] else {}, _prefix=prefix)
    result['decision'] = decision
    return result


def sequential(run, rows, products, count=10, dimension=6, seed=0, budget=None, **options):
    def policy(observe, designs, d, limit, key):
        return sequential_screen(observe, designs, d, limit, key, products, **options)
    return adaptive(run, rows, count, dimension, seed, budget, _policy=policy)
