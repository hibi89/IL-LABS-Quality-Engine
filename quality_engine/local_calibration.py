"""Select earlier evidence per score bin and check the result on separate controls."""
from dataclasses import dataclass, replace
from math import isclose, lgamma, log, log1p

from .calibration import _bucket, _check, fit
from .contracts import digest, require
from .drift import Panel, _binding
from .recurrence import _support
from .risk import Gate, decided_gate, triage


@dataclass(frozen=True)
class Routing:
    as_of: int
    probe_at: int
    controls: int
    max_age: int
    minimum_probe: int
    periods: tuple
    earlier_ids: frozenset
    probe: str
    labeled: int
    common: int
    selected_bins: tuple
    withheld: tuple
    uniform: bool
    reason: str | None
    binding: str
    seal: str = ''

    def describe(self):
        return dict(as_of=self.as_of,probe_at=self.probe_at,controls=self.controls,
                    max_age=self.max_age,minimum_probe=self.minimum_probe,
                    periods=[list(v) for v in self.periods],archive_ids=digest(sorted(self.earlier_ids)),
                    probe=self.probe,labeled=self.labeled,common=self.common,
                    selected_bins=list(self.selected_bins),withheld=list(self.withheld),
                    uniform=self.uniform,reason=self.reason,expired=self.reason=='expired_labels',
                    binding=self.binding)


def _pick(counts, m, k, uniform):
    """Compare *ordered* observations. An unknown rate has a Beta(1,1) prior."""
    if not m:
        return None,'unobserved'
    if not counts:
        return None,'no_history'
    # Stable for histories with 0 or n positives and for very large probes.
    best = None
    highest = None
    for index,(n,positive) in counts:
        rate = (positive+1)/(n+2)
        value = k*log(rate)+(m-k)*log1p(-rate)
        if highest is None or value>highest or isclose(value,highest,rel_tol=1e-13,abs_tol=1e-12):
            highest,best = value,index
    unknown = lgamma(k+1)+lgamma(m-k+1)-lgamma(m+2)
    if uniform and (unknown>=highest or isclose(unknown,highest,rel_tol=1e-13,abs_tol=1e-12)):
        return None,'unfamiliar'
    return best,None


def route(periods,probe,controls,*,as_of,max_age=7,minimum_probe=30,uniform=True):
    """Pick from older training counts only. Recalibrate on untouched subsequent controls."""
    require(all(type(p) is Panel and type(p.at) is int for p in (probe,controls))
            and type(as_of) is int and probe.at<controls.at<as_of,'invalid panel order')
    require(all(type(n) is int and n>=1 for n in (max_age,minimum_probe))
            and type(uniform) is bool,'invalid routing parameters')
    require(type(periods) is tuple and periods,'missing periods')
    _check(probe.rows)
    known = _support(periods,probe)
    template = periods[0].model
    require(periods[0].gate.decided_percent==4,'need a four percent archive')
    minimum = template['minimum']
    current = fit(probe.rows,bins=len(template['counts']),minimum=minimum)
    active = [j for j,p in enumerate(periods) if as_of-p.train<=max_age]
    counts,selected,withheld = [],[],[]
    common = 0
    for i,(m,k) in enumerate(current['counts']):
        available = [(j,periods[j].model['counts'][i]) for j in active
                     if periods[j].model['counts'][i][0]>=minimum]
        if available:
            common += m
        index,reason = _pick(available,m,k,uniform)
        counts.append([0,0] if index is None else list(periods[index].model['counts'][i]))
        selected.append(index)
        withheld.append(reason)
    evidence = tuple((p.train,p.controls,p.gate.learner,p.binding) for p in periods)
    source = digest([evidence,current['training'],selected,withheld,uniform])
    # A mixture of different historical bin sizes is not a contemporary score distribution.
    model = dict(version=1,minimum=minimum,counts=counts,training=source,
                 score_counts=[n for n,_ in current['counts']],ids=sorted(known))
    gate = decided_gate(model,controls.rows,percent=4,ordering='local')
    reason = None
    if not active or as_of-probe.at>2:
        reason = 'expired_labels'
    elif common<minimum_probe:
        reason = 'insufficient_probe'
    elif not any(i is not None for i in selected):
        reason = 'unfamiliar_profile'
    elif gate.cutoff is None:
        reason = 'unsupported_controls'
    result = Routing(as_of,probe.at,controls.at,max_age,minimum_probe,evidence,known,
                     current['training'],len(probe.rows),common,tuple(selected),tuple(withheld),
                     uniform,reason,_binding(gate))
    return model,gate,replace(result,seal=digest(result.describe()))


def validate(history,gate,at):
    require(type(history) is Routing and type(gate) is Gate and type(at) is int
            and history.as_of==at and history.probe_at<history.controls<at,
            'invalid routing clock')
    require(history.binding==_binding(gate) and history.seal==digest(history.describe()),
            'different routing evidence')
    if history.reason is None:
        require(at-history.probe_at==2 and history.common>=history.minimum_probe
                and gate.cutoff is not None and any(v is not None for v in history.selected_bins)
                and all(v is None or (0<=v<len(history.periods)
                        and at-history.periods[v][0]<=history.max_age) for v in history.selected_bins),
                'invalid use of held bins')


def apply(model,gate,history,items,*,at):
    validate(history,gate,at)
    result = triage(model,gate,items)
    if history.reason:
        result['guarded'] = [dict(decision=None,probability=None,reason=history.reason) for _ in items]
    else:
        for row,item in zip(result['guarded'],items,strict=True):
            if row['reason']=='low_support':
                row['reason'] = history.withheld[_bucket(model,item['score'])]
    result['history'] = history.describe()
    return result
