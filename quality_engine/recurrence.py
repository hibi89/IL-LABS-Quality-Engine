"""Choose an already calibrated period using earlier, separately checked inputs."""
from dataclasses import dataclass
from functools import lru_cache
from fractions import Fraction
from math import exp, log, log1p, sqrt

from .calibration import _check, _bucket, fit, shift
from .contracts import digest, require
from .drift import Panel, _binding
from .risk import Gate, decided_gate, triage


@dataclass(frozen=True)
class Period:
    train: int
    controls: int
    model: dict
    gate: Gate
    binding: str


@dataclass(frozen=True)
class Selection:
    as_of: int
    probe_at: int
    max_age: int
    max_probe_age: int
    minimum_probe: int
    earlier_ids: frozenset
    periods: tuple
    probe: str
    rule: str
    selected: int
    common: int
    labeled: int
    losses: tuple
    distances: tuple
    compared: int
    changed: tuple
    negatives: int
    flags: int
    critical: int
    reason: str | None

    def describe(self):
        chosen = self.periods[self.selected]
        return dict(as_of=self.as_of,recent=chosen[0],controls=chosen[1],
                    max_age=self.max_age,expired=self.reason=='expired_labels',
                    changed_bins=list(self.changed),compared_bins=self.compared,
                    periods=[list(v) for v in self.periods],selected=self.selected,
                    archive_ids=digest(sorted(self.earlier_ids)),probe=self.probe,
                    probe_at=self.probe_at,max_probe_age=self.max_probe_age,
                    minimum_probe=self.minimum_probe,rule=self.rule,common=self.common,
                    labeled=self.labeled,losses=list(self.losses),distances=list(self.distances),
                    loss_order='exact-bin-brier-v1',
                    probe_negatives=self.negatives,probe_flags=self.flags,
                    critical=self.critical,reason=self.reason)


def prepare(pairs, *, bins=12, minimum=30, percent=4):
    """Chronological (training, controls) pairs. Labels never come from a scored run."""
    require(type(pairs) in (list,tuple) and 1<=len(pairs)<=8, 'expected 1..8 periods')
    result = []
    used = set()
    for pair in pairs:
        require(type(pair) in (list,tuple) and len(pair)==2 and
                all(type(p) is Panel and type(p.at) is int for p in pair),'invalid labeled period')
        data,controls = pair
        require(data.at<controls.at and (not result or result[-1].controls<data.at),
                'overlapping time ranges')
        model = fit(data.rows,bins=bins,minimum=minimum)
        gate = decided_gate(model,controls.rows,percent=percent,ordering='local')
        require(used.isdisjoint(model['ids']) and used.isdisjoint(gate.heldout_ids),
                'repeated label across periods')
        used.update(model['ids'])
        used.update(gate.heldout_ids)
        result.append(Period(data.at,controls.at,model,gate,_binding(gate)))
    return tuple(result)


@lru_cache(maxsize=2048)
def _critical(n, count):
    """First alarm count with an upper Binomial(n, .05) tail below .025/count."""
    log_mass = n*log1p(-.05)
    cdf = 0.
    for i in range(n+1):
        cdf += exp(log_mass)
        if cdf >= 1-.025/count+1e-12:
            return i+1
        if i<n:
            log_mass += log(n-i)-log(i+1)-log(19)
    return n+1


def _support(periods,probe):
    """Disjointness is rechecked even if two independently prepared lists are joined."""
    require(type(periods) is tuple and 1<=len(periods)<=8 and
            all(type(p) is Period and type(p.gate) is Gate for p in periods),'invalid periods')
    signature = None
    known = set()
    last = None
    for p in periods:
        require(type(p.train) is int and type(p.controls) is int and
                p.train<p.controls and (last is None or last<p.train),'dates out of order')
        require(digest(p.model)==p.gate.learner and _binding(p.gate)==p.binding,
                'changed calibration')
        current = len(p.model['counts']),p.model['minimum'],p.gate.decided_percent
        require((signature is None or signature==current) and p.gate.ordering=='local',
                'inconsistent calibration settings')
        signature,last = current,p.controls
        for ids in (p.model['ids'],p.gate.heldout_ids):
            require(known.isdisjoint(ids),'overlapping label samples')
            known.update(ids)
    require(last<probe.at,'probe must follow historical calibration')
    ids = {digest(row['id']) for row in probe.rows}
    require(known.isdisjoint(ids),'overlapping current probe')
    return frozenset(known|ids)


def _test(period, probe, count):
    model = period.model
    cells = model['counts']
    current = fit(probe.rows,bins=len(cells),minimum=model['minimum'])
    changed = []
    compared = 0
    for i,((n,a),(m,b)) in enumerate(zip(cells,current['counts'],strict=True)):
        if n>=model['minimum'] and m:
            compared += 1
            bound = sqrt(.5*(1/n+1/m)*log(2*len(cells)*count/.025))
            if abs(a/n-b/m)>bound:
                changed.append(i)
    inputs = [dict(id=r['id'],score=r['score']) for r in probe.rows]
    answers = triage(model,period.gate,inputs)['guarded']
    negative = [v['decision'] for v,r in zip(answers,probe.rows,strict=True)
                if not r['label'] and v['decision'] is not None]
    n = len(negative)
    return tuple(changed),compared,n,sum(negative),_critical(n,count)


def _brier(counts,observed):
    """Exact mean over eligible bins. Only the reported losses are rounded to float."""
    total = sum(m for m,_ in observed)
    if not total:
        return None
    loss = Fraction()
    for (n,a),(m,b) in zip(counts,observed,strict=True):
        if m:
            # p=(a+1)/(n+2), so the numerator of (1-p) is n+1-a.
            loss += Fraction((m-b)*(a+1)**2+b*(n+1-a)**2,(n+2)**2)
    return loss/total


def choose(periods, probe, *, as_of, max_age, max_probe_age=1, minimum_probe=30, rule='checked'):
    """Select before receiving any evaluation items. Insufficient support causes a hold."""
    require(type(probe) is Panel and type(probe.at) is int and type(as_of) is int
            and probe.at<as_of, 'expected a strictly earlier probe')
    require(all(type(x) is int and x>=1 for x in (max_age,max_probe_age,minimum_probe)),
            'invalid probe requirements')
    require(rule in ('score','loss','checked'),'unknown selection rule')
    _check(probe.rows)
    known = _support(periods,probe)
    fresh = [i for i,p in enumerate(periods) if as_of-p.train<=max_age]
    usable = [i for i in fresh if periods[i].gate.cutoff is not None]
    choices = usable or fresh or [len(periods)-1]
    scores = [r['score'] for r in probe.rows]
    bins = periods[0].model
    common = [(_bucket(bins,r['score']),r['label']) for r in probe.rows if r['score'] is not None]
    common = [(b,y) for b,y in common if all(periods[i].model['counts'][b][0]>=bins['minimum']
                                              for i in choices)]
    distances = tuple(shift(p.model,scores) for p in periods)

    observed = [[0,0] for _ in bins['counts']]
    for b,y in common:
        observed[b][0] += 1
        observed[b][1] += int(y)
    exact = tuple(_brier(p.model['counts'],observed) if i in choices else None
                  for i,p in enumerate(periods))
    losses = tuple(float(value) if value is not None else None for value in exact)
    ranking = distances if rule=='score' else exact
    best = min(choices,key=lambda i:(ranking[i] if ranking[i] is not None else 2.,-i))
    chosen = periods[best]
    changed,compared,n,flags,critical = _test(chosen,probe,len(periods))
    reason = None
    if not fresh or as_of-probe.at>max_probe_age:
        reason = 'expired_labels'
    elif not usable:
        reason = 'unsupported_controls'
    elif len(common)<minimum_probe or distances[best] is None:
        reason = 'insufficient_probe'
    elif rule=='checked' and (changed or flags>=critical):
        reason = 'contradictory_probe'
    evidence = tuple((p.train,p.controls,p.gate.learner,p.binding) for p in periods)
    receipt = Selection(as_of,probe.at,max_age,max_probe_age,minimum_probe,known,evidence,
                        digest(probe.rows),rule,best,len(common),len(probe.rows),losses,
                        distances,compared,changed,n,flags,critical,reason)
    return chosen.model,chosen.gate,receipt


def validate(history,gate,at):
    require(type(history) is Selection and type(gate) is Gate and
            type(at) is int and history.as_of==at,'changed probe clock')
    require(type(history.selected) is int and 0<=history.selected<len(history.periods) and
            history.periods[history.selected][2:]==(gate.learner,_binding(gate)),
            'different selected calibration')
    t,c,_,_ = history.periods[history.selected]
    require(t<c<history.probe_at<at,'invalid selection sequence')
    if history.reason is None:
        require(at-t<=history.max_age and at-history.probe_at<=history.max_probe_age and
                gate.cutoff is not None and history.common>=history.minimum_probe and
                (history.rule!='checked' or (not history.changed and history.flags<history.critical)),
                'invalid release of held evidence')


def apply(model,gate,history,items,*,at):
    validate(history,gate,at)
    results = triage(model,gate,items)
    require(history.earlier_ids.isdisjoint(digest(x['id']) for x in items),
            'probe or history overlaps evaluation')
    if history.reason:
        results['guarded'] = [dict(decision=None,probability=None,reason=history.reason) for _ in items]
    results['history'] = history.describe()
    return results
