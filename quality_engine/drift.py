"""Time-separated labeled panels for advisory calibration. No test labels here."""
from dataclasses import dataclass
from math import log, sqrt

from .calibration import fit, shift
from .contracts import digest, require
from .risk import Gate, decided_gate, triage


@dataclass(frozen=True)
class Panel:
    """An externally labeled cohort. at is when its labels became available."""
    at: int
    rows: list


@dataclass(frozen=True)
class History:
    earlier: int
    recent: int
    controls: int
    as_of: int
    max_age: int
    earlier_digest: str
    earlier_ids: frozenset
    prior_shift: float | None
    changed: tuple
    compared: int
    bound_model: str
    bound_controls: str

    def describe(self):
        return dict(earlier=self.earlier,recent=self.recent,controls=self.controls,
                    as_of=self.as_of,max_age=self.max_age,expired=self.expired,
                    archive=self.earlier_digest,archive_ids=digest(sorted(self.earlier_ids)),
                    score_shift=self.prior_shift,changed_bins=list(self.changed),
                    compared_bins=self.compared)

    @property
    def expired(self):
        return self.as_of-self.recent>self.max_age


def _differences(first,second):
    """Two-sample bounded-mean screen. Bonferroni across all predeclared bins."""
    old,new = first['counts'],second['counts']
    changed = []
    compared = 0
    for i,((n,a),(m,b)) in enumerate(zip(old,new,strict=True)):
        if n<first['minimum'] or m<second['minimum']:
            continue
        compared += 1
        width = sqrt(.5*(1/n+1/m)*log(2*len(old)/.05))
        if abs(a/n-b/m)>width:
            changed.append(i)
    return tuple(changed),compared


def _binding(gate):
    return digest(dict(vars(gate),heldout_ids=sorted(gate.heldout_ids)))


def refresh(earlier,recent,controls,*,as_of,max_age,bins=12,minimum=30,percent=5,ordering='local'):
    """Fit the ranking on recent labels, then limit it on untouched later controls."""
    panels = (earlier,recent,controls)
    require(all(type(p) is Panel and type(p.at) is int for p in panels)
            and type(as_of) is int and type(max_age) is int and max_age>=1,
            'expected integer observation times and a positive age limit')
    require(earlier.at<recent.at<controls.at<as_of,'panels must strictly precede prediction')
    old = fit(earlier.rows,bins=bins,minimum=minimum)
    model = fit(recent.rows,bins=bins,minimum=minimum)
    gate = decided_gate(model,controls.rows,percent=percent,ordering=ordering)
    archive = frozenset(old['ids'])
    require(archive.isdisjoint(model['ids']) and archive.isdisjoint(gate.heldout_ids),
            'overlapping label windows')
    changed,count = _differences(old,model)
    distance = shift(old,[item['score'] for item in recent.rows])
    history = History(earlier.at,recent.at,controls.at,as_of,max_age,old['training'],
                      archive,distance,changed,count,gate.learner,_binding(gate))
    return model,gate,history


def validate(history,gate,at):
    require(type(history) is History and type(gate) is Gate and
            (history.bound_model,history.bound_controls)==(gate.learner,_binding(gate)),
            'wrong calibration history')
    require(type(at) is int and history.as_of==at,'different prediction time')


def apply(model,gate,history,items,*,at):
    """Inputs are only {id,score}. A new timestamp requires rebuilding the assessment."""
    validate(history,gate,at)
    result = triage(model,gate,items)
    require(history.earlier_ids.isdisjoint(digest(row['id']) for row in items),
            'overlap with earlier labels')
    reason = 'expired_labels' if history.expired else (
        'unsupported_controls' if gate.cutoff is None else None)
    if reason:
        result['guarded'] = [dict(decision=None,probability=None,reason=reason) for _ in items]
    result['history'] = history.describe()
    return result
