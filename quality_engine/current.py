"""Calibrate a single past ranking on fresh controls, bound to the observed revision."""
from dataclasses import asdict,dataclass,replace
from hashlib import sha256
import re

from .calibration import fit
from .contracts import digest,require
from .drift import Panel,_binding
from .recurrence import Selection,choose
from .risk import Gate,decided_gate,triage


@dataclass(frozen=True)
class Scope:
    release: str
    inputs: str
    contract: str
    sensor: str

    def __post_init__(self):
        require(all(type(v) is str and re.fullmatch('[0-9a-f]{64}',v)
                    for v in vars(self).values()),'expected four lowercase SHA-256 identifiers')

    @classmethod
    def capture(cls,*,release,inputs,contract,sensor):
        """The adapter supplies local bytes, never a URL, executable command or customer data."""
        parts = (release,inputs,contract,sensor)
        require(all(type(v) is bytes and v for v in parts),'missing revision material')
        return cls(*(sha256(v).hexdigest() for v in parts))


@dataclass(frozen=True)
class Sample:
    panel: Panel
    scope: Scope


@dataclass(frozen=True)
class Checkpoint:
    selection: Selection
    controls: int
    probe_scope: Scope
    control_scope: Scope
    target: Scope
    earlier_ids: frozenset
    prior: str | None
    binding: str
    reason: str | None
    seal: str = ''

    @property
    def as_of(self):
        return self.selection.as_of

    @property
    def differences(self):
        return [k for k in vars(self.target) if not (
            getattr(self.probe_scope,k)==getattr(self.control_scope,k)==getattr(self.target,k))]

    def describe(self):
        return dict(as_of=self.as_of,controls=self.controls,probe_at=self.selection.probe_at,
                    current_scope=asdict(self.target),probe_scope=asdict(self.probe_scope),
                    control_scope=asdict(self.control_scope),differences=self.differences,
                    selection=self.selection.describe(),archive_ids=digest(sorted(self.earlier_ids)),
                    prior=self.prior,binding=self.binding,reason=self.reason)


def validate(history,gate,at):
    require(type(history) is Checkpoint and type(history.selection) is Selection
            and type(gate) is Gate and type(at) is int and at==history.as_of,
            'changed prediction time or certificate')
    require(history.seal==digest(history.describe()) and history.binding==_binding(gate)
            and history.selection.rule=='loss' and gate.decided_percent==4
            and gate.ordering=='local','changed selection or controls')
    require(history.selection.probe_at<history.controls<at,'invalid current windows')
    if history.reason is None:
        require(not history.differences and at-history.selection.probe_at==2
                and not history.selection.reason and gate.cutoff is not None,
                'invalid use of obsolete calibration')


def calibrate(archive,probe,controls,*,as_of,target,previous=None):
    """Rank on a prior probe. The subsequent independent controls can only limit alerts."""
    require(type(as_of) is int and type(target) is Scope
            and all(type(s) is Sample and type(s.scope) is Scope and type(s.panel) is Panel
                    and type(s.panel.at) is int for s in (probe,controls))
            and probe.panel.at<controls.panel.at<as_of,'invalid scope or dates')
    model,_,selection = choose(archive,probe.panel,as_of=as_of,max_age=8,
                               max_probe_age=2,minimum_probe=30,rule='loss')
    require(archive[0].gate.decided_percent==4,'expected a four percent archive')
    prior = None
    known = selection.earlier_ids
    if previous is not None:
        require(type(previous) is tuple and len(previous)==3 and
                type(previous[2]) is Checkpoint,'expected a previous calibration')
        old,guard,before = previous
        validate(before,guard,before.as_of)
        require(digest(old)==guard.learner and before.as_of<=probe.panel.at and
                before.selection.periods==selection.periods,'different or future history')
        prior = before.seal
        earlier = before.earlier_ids|guard.heldout_ids
        require(earlier.isdisjoint(digest(r['id']) for r in probe.panel.rows),
                'reused earlier probe or controls')
        known = known|earlier
    recent = fit(probe.panel.rows,bins=len(model['counts']),minimum=model['minimum'])
    learner = dict(model,ids=sorted(known),score_counts=[n for n,k in recent['counts']])
    gate = decided_gate(learner,controls.panel.rows,ordering='local',percent=4)
    reason = selection.reason
    if not (probe.scope==controls.scope==target):
        reason = 'scope_changed'
    elif reason is None and gate.cutoff is None:
        reason = 'unsupported_controls'
    record = Checkpoint(selection,controls.panel.at,probe.scope,controls.scope,target,
                        known,prior,_binding(gate),reason)
    return learner,gate,replace(record,seal=digest(record.describe()))


def apply(model,gate,history,items,*,at,target):
    """Recheck the live scope, including at the end of a paused or delayed evaluation."""
    validate(history,gate,at)
    require(type(target) is Scope and target==history.target,'revision changed during evaluation')
    result = triage(model,gate,items)
    if history.reason:
        for key in ('guarded','unrestricted'):
            result[key] = [dict(decision=None,probability=None,reason=history.reason) for _ in items]
    result['history'] = history.describe()
    return result
