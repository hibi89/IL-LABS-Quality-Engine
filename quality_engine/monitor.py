"""A single prespecified negative-control check after the latest calibration."""
from dataclasses import dataclass,replace
from fractions import Fraction
from functools import lru_cache
from math import comb

from . import current
from .calibration import _check
from .contracts import digest,require
from .drift import Panel

SIZES = (60,120,240)


@lru_cache(maxsize=1024,typed=True)
def upper_tail(n,k):
    """Exact one-sided P(X >= k), X ~ Binomial(n, .05), for one fixed check."""
    require(type(n) is int and type(k) is int and 0<=k<=n<=max(SIZES),'invalid alarm counts')
    if n==0:
        return None
    return Fraction(sum(comb(n,i)*19**(n-i) for i in range(k,n+1)),20**n)


@dataclass(frozen=True)
class Monitor:
    active: current.Checkpoint
    original: str
    examined: int
    source: str
    sample_ids: frozenset
    size: int
    negatives: int
    decided: int
    flags: int
    renewed: bool
    seal: str = ''

    @property
    def target(self):
        return self.active.target

    @property
    def as_of(self):
        return self.active.as_of

    @property
    def earlier_ids(self):
        return self.active.earlier_ids|self.sample_ids

    @property
    def alarm(self):
        tail = upper_tail(self.decided,self.flags)
        return None if tail is None else tail<=Fraction(1,20)

    @property
    def reason(self):
        if self.active.reason:
            return self.active.reason
        if self.alarm is None:
            return 'no_decided_negatives'
        if self.alarm and not self.renewed:
            return 'negative_alarm'
        return None

    def describe(self):
        tail = upper_tail(self.decided,self.flags)
        return dict(check='negative_tail',active=self.active.describe(),as_of=self.as_of,
                    previous=self.original,examined=self.examined,source=self.source,
                    sample_ids=digest(sorted(self.sample_ids)),size=self.size,
                    negatives=self.negatives,decided=self.decided,flags=self.flags,
                    tail=float(tail) if tail is not None else None,alarm=self.alarm,
                    renewed=self.renewed,reason=self.reason)


def validate(record,gate,at):
    require(type(record) is Monitor and type(record.active) is current.Checkpoint,
            'invalid alarm evidence')
    current.validate(record.active,gate,at)
    require(type(record.size) is int and record.size in SIZES and
            type(record.sample_ids) is frozenset and len(record.sample_ids)==record.size and
            all(type(n) is int for n in (record.negatives,record.decided,record.flags,record.examined))
            and 0<=record.flags<=record.decided<=record.negatives<=record.size
            and type(record.renewed) is bool,'inconsistent alarm sample')
    require(record.sample_ids.isdisjoint(record.active.earlier_ids|gate.heldout_ids),
            'alarm labels reused in selection')
    if record.renewed:
        require(record.alarm is True and record.original==record.active.prior
                and record.examined==at-2 and record.active.selection.probe_at==record.examined
                and record.active.controls==at-1,'not a fresh renewal')
    else:
        require(record.original==record.active.seal and record.examined==at,
                'alarm belongs to another calibration')
    require(record.seal==digest(record.describe()),'changed alarm evidence')


def inspect(model,gate,history,sample,*,size,target):
    """Apply a locked gate once. No optimization on the sentinel labels."""
    require(type(history) is current.Checkpoint and type(sample) is current.Sample
            and type(sample.panel) is Panel and type(sample.panel.at) is int
            and sample.panel.at==history.as_of and sample.scope==target==history.target
            and type(size) is int and size in SIZES,'wrong revision, clock or design')
    rows = sample.panel.rows
    _check(rows)
    require(len(rows)==size,'expected the prespecified number of labels')
    items = [dict(id=r['id'],score=r['score']) for r in rows]
    values = current.apply(model,gate,history,items,at=history.as_of,target=target)['guarded']
    decisions = [v['decision'] for r,v in zip(rows,values,strict=True) if not r['label']]
    record = Monitor(history,history.seal,history.as_of,digest(rows),
                     frozenset(digest(r['id']) for r in rows),size,len(decisions),
                     sum(d is not None for d in decisions),sum(d is True for d in decisions),False)
    record = replace(record,seal=digest(record.describe()))
    validate(record,gate,history.as_of)
    return model,gate,record


def renew(archive,screened,probe,controls,*,as_of,target):
    """Only a confirmed alarm permits a refresh on two additional disjoint samples."""
    require(type(screened) is tuple and len(screened)==3 and type(screened[2]) is Monitor
            and type(probe) is current.Sample and type(controls) is current.Sample
            and type(probe.panel) is Panel and type(controls.panel) is Panel,
            'expected screened calibration and new samples')
    model,gate,record = screened
    validate(record,gate,record.as_of)
    require(record.reason=='negative_alarm' and not record.renewed and
            type(as_of) is int and as_of==record.as_of+2 and probe.panel.at==record.as_of
            and controls.panel.at==as_of-1 and probe.scope==controls.scope==target==record.target,
            'missing alarm or wrong renewal conditions')
    for panel in (probe.panel,controls.panel):
        _check(panel.rows)
        require(record.sample_ids.isdisjoint(digest(r['id']) for r in panel.rows),
                'alarm observations reused in renewal')
    learner,new_gate,active = current.calibrate(archive,probe,controls,as_of=as_of,target=target,
                                               previous=(model,gate,record.active))
    new = replace(record,active=active,renewed=True)
    new = replace(new,seal=digest(new.describe()))
    validate(new,new_gate,as_of)
    return learner,new_gate,new


def apply(model,gate,history,items,*,at,target):
    validate(history,gate,at)
    require(type(items) is list and all(type(r) is dict and 'id' in r for r in items)
            and history.sample_ids.isdisjoint(digest(r['id']) for r in items),
            'test item overlaps alarm sample')
    result = current.apply(model,gate,history.active,items,at=at,target=target)
    if history.reason:
        for key in ('guarded','unrestricted'):
            result[key] = [dict(decision=None,probability=None,reason=history.reason) for _ in items]
    result['history'] = history.describe()
    return result
