"""Optional independent negative-control gate. No production or release decisions."""
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from math import exp,log,log1p

from .calibration import _check,predict,shift
from .contracts import require, label, keys, number, digest


@dataclass(frozen=True)
class Gate:
    learner: str
    source: str
    heldout_ids: frozenset
    negatives: int
    rank: int | None
    cutoff: float | None
    conditional: bool
    decided_percent: int | None = None
    decided_controls: int = 0
    control_flags: int = 0
    checks: int = 0
    ordering: str = 'score'


def upper_rank(n, *, conditional=True):
    """One-based descending rank. Strictly exceeding the kth score gives a
    conservative 5% gate. The binomial variant targets a 5% tail with 95%
    confidence under iid negative controls. Ties never create new flags.
    """
    require(type(n) is int and 0<=n<=100000 and type(conditional) is bool,'invalid gate size')
    if not conditional:
        return (n+1)//20
    return _rank(n, 20)


@lru_cache(maxsize=4096)
def _rank(n, denominator):
    # Largest k with Pr(Binomial(n, 1/denominator) < k) <= .05. Advance the mass in
    # log space to avoid underflow on larger archives. Round conservatively.
    total = 0.
    mass = n*log1p(-1/denominator)
    for i in range(n+1):
        total += exp(mass)
        if total>=.05-1e-12:
            return i
        if i<n:
            mass += log(n-i)-log(i+1)-log(denominator-1)
    raise ValueError('binomial accumulation failed')


def calibrate_gate(model, controls, *, conditional=True):
    """An untouched, separately labeled control set. Scores increase with risk."""
    _check(controls)
    ids = frozenset(digest(r['id']) for r in controls)
    require(ids.isdisjoint(model['ids']),'controls overlap training')
    negatives = sorted((r['score'] for r in controls if not r['label'] and
                        r['score'] is not None),reverse=True)
    k = upper_rank(len(negatives),conditional=conditional)
    return Gate(digest(model),digest(controls),ids,len(negatives),k,
                negatives[k-1] if k else None,conditional)


def priority(model, score, ordering):
    """Sort supported alerts only. Neighbor slopes can run in either direction."""
    require(ordering in ('score','local'), 'unknown alert order')
    number(score,0,1)
    if ordering=='score':
        return score
    counts = model['counts']
    position = score*len(counts)
    i = min(len(counts)-1,int(position))

    def rate(j):
        total,positive = counts[j]
        return (positive+1)/(total+2)

    left = i-1 if i>0 and counts[i-1][0]>=model['minimum'] else i
    right = i+1 if i+1<len(counts) and counts[i+1][0]>=model['minimum'] else i
    slope = (rate(right)-rate(left))/max(1,right-left)
    # The extrapolation is in [-.5, 1.5]. Clipping would collapse extreme
    # scores into a single tie. This is a priority, not a probability.
    return (.5+rate(i)+(position-i-.5)*slope)/2


def decided_gate(model, controls, *, percent=5, ordering='score'):
    """Screen strict-to-loose cutoffs, stopping at the first unsupported one.

    For a *fixed* cutoff condition on the number of decided normal controls.
    Use a lower-tail binomial test of the null that the false-alarm fraction
    among decisions is at least the target. Never re-order or skip ahead.
    """
    require(ordering in ('score','local'), 'unknown alert order')
    require(type(percent) is int and percent in (4,5), 'use a preselected 4 or 5 percent target')
    _check(controls)
    ids = frozenset(digest(r['id']) for r in controls)
    require(ids.isdisjoint(model['ids']), 'controls overlap training')
    negatives = [x['score'] for x in controls if not x['label'] and x['score'] is not None]
    positive, tn = [], 0
    for score in negatives:
        verdict = predict(model, score)['decision']
        if verdict is True:
            positive.append(priority(model,score,ordering))
        elif verdict is False:
            tn += 1
    positive.sort()
    cutoff, selected, checks = None, 0, 0
    for k in range(200, -1, -1):
        threshold = k/200
        fp = len(positive)-bisect_right(positive, threshold)
        checks += 1
        if fp >= _rank(tn+fp, 100//percent):
            break
        cutoff, selected = threshold, fp
    return Gate(digest(model), digest(controls), ids, len(negatives), None, cutoff, True,
                percent, tn+selected, selected, checks, ordering)


def triage(model,gate,items):
    """Only unlabeled scores enter the prediction path. A blocked alert is a
    hold, never an automatic negative or an inferred pass.
    """
    require(isinstance(gate,Gate) and gate.learner==digest(model),'gate does not match learner')
    require(type(items) is list and 0<len(items)<=100000,'invalid audit sample')
    require(gate.ordering in ('score','local') and
            (gate.ordering=='score' or gate.decided_percent is not None),'invalid gate order')
    seen, scores = set(), []
    for item in items:
        keys(item,('id','score'))
        key = digest(label(item['id']))
        require(key not in seen,'duplicate test item')
        seen.add(key)
        score = item['score']
        if score is not None:
            number(score,0,1)
        scores.append(score)
    require(seen.isdisjoint(model['ids']) and seen.isdisjoint(gate.heldout_ids),
            'test overlaps training or controls')
    drift = shift(model,scores)
    predictions = [predict(model,x,drift=drift) for x in scores]
    guarded = []
    for score,record in zip(scores,predictions):
        reason = None
        if record['decision'] is True:
            if gate.cutoff is None:
                reason = 'few_negatives'
            elif priority(model,score,gate.ordering)<=gate.cutoff:
                reason = 'negative_control'
        guarded.append(dict(record,decision=None,reason=reason) if reason else record.copy())
    return dict(drift=drift,unrestricted=predictions,guarded=guarded,
                controls=gate.negatives,rank=gate.rank,conditional=gate.conditional,
                source=gate.source,cutoff=gate.cutoff,
                **({'ordering':gate.ordering} if gate.ordering!='score' else {}),
                **({'decided_percent':gate.decided_percent,'decided_controls':gate.decided_controls,
                    'control_flags':gate.control_flags,'checks':gate.checks}
                   if gate.decided_percent is not None else {}))
