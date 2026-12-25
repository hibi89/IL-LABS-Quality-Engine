"""Optional score review of completed input observations. Does not drive the search."""
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass

from . import drift as periods
from . import current, local_calibration, monitor, recurrence
from .calibration import fit,metrics
from .contracts import digest,label,number,require
from .risk import Gate,calibrate_gate,decided_gate,triage


@dataclass(frozen=True)
class Review:
    """Use from_history to fit once. The score function must be pure and local."""
    version: str
    measure: object
    learner: dict
    gate: Gate
    history: periods.History | recurrence.Selection | local_calibration.Routing | current.Checkpoint | monitor.Monitor | None = None
    scope: object = None


def from_history(version,measure,training,controls,*,bins=5,minimum=10,decided_percent=None):
    """Training and control rows are externally labeled, unseen by the target planner."""
    model = fit(training,bins=bins,minimum=minimum)
    gate = (calibrate_gate(model,controls) if decided_percent is None else
            decided_gate(model,controls,percent=decided_percent))
    result = Review(version,measure,model,gate)
    describe(result)
    return result


def from_windows(version,measure,earlier,recent,controls,*,as_of,max_age,bins=12,minimum=30,
                 percent=5,ordering='local'):
    model,gate,history = periods.refresh(earlier,recent,controls,as_of=as_of,max_age=max_age,
                                        bins=bins,minimum=minimum,percent=percent,ordering=ordering)
    result = Review(version,measure,model,gate,history)
    describe(result)
    return result


def from_periods(version,measure,archive,probe,*,as_of,max_age,max_probe_age=1,minimum_probe=30):
    """Only the checked selection is exposed to the campaign adapter."""
    model,gate,selection = recurrence.choose(archive,probe,as_of=as_of,max_age=max_age,
                                             max_probe_age=max_probe_age,minimum_probe=minimum_probe)
    study = Review(version,measure,model,gate,selection)
    describe(study)
    return study


def from_local(version,measure,archive,probe,controls,*,as_of,max_age=7,minimum_probe=30):
    """Use only screened bins, always guarded with fresh independent controls."""
    model,gate,history = local_calibration.route(archive,probe,controls,as_of=as_of,
                                                max_age=max_age,minimum_probe=minimum_probe)
    study = Review(version,measure,model,gate,history)
    describe(study)
    return study


def from_current(version,measure,archive,probe,controls,*,as_of,scope,previous=None):
    """The trusted, local scope reader is called again when planning and when scoring."""
    require(callable(scope),'missing evaluation scope')
    if previous is not None:
        require(type(previous) is Review and type(previous.history) is current.Checkpoint
                and previous.version==version,'invalid previous assessment')
        previous = previous.learner,previous.gate,previous.history
    model,gate,record = current.calibrate(archive,probe,controls,as_of=as_of,
                                          target=scope(),previous=previous)
    study = Review(version,measure,model,gate,record,scope)
    describe(study)
    return study


def check_current(study,sample,*,size):
    """Use one disjoint, labeled preflight at the current decision point."""
    require(type(study) is Review and type(study.history) is current.Checkpoint,
            'expected a bound current calibration')
    describe(study)
    model,gate,evidence = monitor.inspect(study.learner,study.gate,study.history,sample,
                                          size=size,target=study.scope())
    result = Review(study.version,study.measure,model,gate,evidence,study.scope)
    describe(result)
    return result


def renew_current(study,archive,probe,controls,*,as_of):
    require(type(study) is Review and type(study.history) is monitor.Monitor,
            'expected a prespecified alarm check')
    describe(study)
    checked = study.learner,study.gate,study.history
    model,gate,evidence = monitor.renew(archive,checked,probe,controls,as_of=as_of,target=study.scope())
    result = Review(study.version,study.measure,model,gate,evidence,study.scope)
    describe(result)
    return result


def _period_module(history):
    if type(history) is monitor.Monitor:
        return monitor
    if type(history) is current.Checkpoint:
        return current
    if type(history) is local_calibration.Routing:
        return local_calibration
    return recurrence if type(history) is recurrence.Selection else periods


def input_id(index,data):
    """Stable input ID across revisions. Use the same index convention in old labels."""
    return digest([index,data])


def describe(study):
    if study is None:
        return None
    require(isinstance(study,Review) and callable(study.measure),'invalid score review')
    gate = study.gate
    require(isinstance(gate,Gate) and gate.conditional and gate.learner==digest(study.learner),
            'inconsistent controls or learner')
    extra = {}
    if type(study.history) in (current.Checkpoint,monitor.Monitor):
        require(callable(study.scope) and study.scope()==study.history.target,
                'revision changed since calibration')
    else:
        require(study.scope is None,'unbound revision reader')
    if study.history is not None:
        _period_module(study.history).validate(study.history,gate,study.history.as_of)
        if type(study.history) is recurrence.Selection:
            require(study.history.rule=='checked','unchecked period comparison')
        if type(study.history) is local_calibration.Routing:
            require(study.history.uniform,'research comparison only')
        extra.update(history=study.history.describe(),ordering=gate.ordering)
    else:
        require(gate.ordering=='score','local ordering requires dated labels')
    return dict(version=label(study.version),model=gate.learner,controls=gate.source,**extra,
                negatives=gate.negatives,rank=gate.rank,cutoff=gate.cutoff,
                control_ids=digest(sorted(gate.heldout_ids)),
                **({'decided_percent':gate.decided_percent,'decided_controls':gate.decided_controls,
                    'control_flags':gate.control_flags,'checks':gate.checks}
                   if gate.decided_percent is not None else {}))


def review(study,spec,observations):
    """Use only recorded outputs. Never request additional target observations."""
    if study is None:
        return None
    require(describe(study)==spec,'changed score review')
    items = []
    unavailable = Counter()
    seen = set()
    for i,_,_,x,status,y,_ in observations:
        ident = input_id(i,x)
        if ident in seen:
            return dict(status='HOLD',reason='duplicate_input')
        seen.add(ident)
        score = None
        if status=='ok':
            try:
                value = study.measure(deepcopy(y))
                if value is None:
                    unavailable['missing_score'] += 1
                else:
                    score = number(value,0,1)
            except Exception:
                unavailable['invalid_score'] += 1
        else:
            unavailable['unavailable_output'] += 1
        items.append(dict(id=ident,score=score))
    if not items:
        return dict(status='HOLD',reason='no_observations')
    known = set(study.learner['ids'])|study.gate.heldout_ids
    if study.history is not None:
        known.update(study.history.earlier_ids)
    if any(digest(key) in known for key in seen):
        return dict(status='HOLD',reason='overlapping_samples')
    if study.history is None:
        result = triage(study.learner,study.gate,items)
    else:
        kwargs = dict(at=study.history.as_of)
        if type(study.history) in (current.Checkpoint,monitor.Monitor):
            kwargs['target'] = study.scope()
        result = _period_module(study.history).apply(study.learner,study.gate,study.history,
                                                     items,**kwargs)
    require(describe(study)==spec,'review changed while scoring')
    estimates = result['guarded']
    counts = Counter({k:0 for k in ('positive','negative','held')})
    for item in estimates:
        value = item['decision']
        counts['held' if value is None else 'positive' if value else 'negative'] += 1
    return dict(status='ADVISORY',spec=spec,total=len(items),counts=dict(counts),
                reasons=dict(Counter(r['reason'] for r in estimates)),
                unavailable=dict(unavailable),drift=result['drift'],estimates=estimates)


def compare(report,cases):
    """External adapter verdicts are a separate comparison, never fitted labels."""
    if report is None or report['status']!='ADVISORY':
        return
    labels,estimates = [],[]
    for row,record in zip(cases,report['estimates'],strict=True):
        if row['verdict'] in ('PASS','FAIL'):
            labels.append(row['verdict']=='FAIL')
            estimates.append(record)
    report['comparison'] = metrics(labels,estimates) if labels else None
    if labels:
        scored = report['comparison']
        n = scored['fp'] + scored['tn'] + scored['held_negative']
        scored['overall_fpr'] = scored['fp']/n if n else None
    report['unlabeled'] = len(cases)-len(labels)
