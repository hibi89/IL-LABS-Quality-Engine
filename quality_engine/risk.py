"""Optional independent negative-control gate. No production or release decisions."""
from dataclasses import dataclass
from math import exp,log,log1p

from .calibration import _check,predict,shift
from .contracts import require, label, keys, number, digest


@dataclass(frozen=True)
class Gate:
    learner: str
    source: str
    heldout_ids: frozenset
    negatives: int
    rank: int
    cutoff: float | None
    conditional: bool


def upper_rank(n, *, conditional=True):
    """One-based descending rank. Strictly exceeding the kth score gives a
    conservative 5% gate. The binomial variant targets a 5% tail with 95%
    confidence under iid negative controls. Ties never create new flags.
    """
    require(type(n) is int and 0<=n<=100000 and type(conditional) is bool,'invalid gate size')
    if not conditional:
        return (n+1)//20
    # Largest k with Pr(Binomial(n,.05) < k) <= .05. Advance the mass in
    # log space to avoid underflow on larger archives. Round conservatively.
    total = 0.
    mass = n*log1p(-.05)
    for i in range(n+1):
        total += exp(mass)
        if total>=.05-1e-12:
            return i
        if i<n:
            mass += log(n-i)-log(i+1)-log(19)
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


def triage(model,gate,items):
    """Only unlabeled scores enter the prediction path. A blocked alert is a
    hold, never an automatic negative or an inferred pass.
    """
    require(isinstance(gate,Gate) and gate.learner==digest(model),'gate does not match learner')
    require(type(items) is list and 0<len(items)<=100000,'invalid audit sample')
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
            elif score<=gate.cutoff:
                reason = 'negative_control'
        guarded.append(dict(record,decision=None,reason=reason) if reason else record.copy())
    return dict(drift=drift,unrestricted=predictions,guarded=guarded,
                controls=gate.negatives,rank=gate.rank,conditional=gate.conditional,
                source=gate.source,cutoff=gate.cutoff)
