"""Atomic, replayable stateful functional checks for trusted Python adapters."""
from dataclasses import dataclass
from copy import deepcopy
from itertools import combinations

from .contracts import canonical,keys,label,require
from .scenarios import replay


@dataclass(frozen=True)
class Timeline:
    """Names and versions identify caller-controlled setup and independent criteria."""
    version: str
    oracle_version: str
    initial: object
    plans: dict
    factory: object
    oracle: object = None
    reduction: int = 0


def describe(study):
    if study is None:
        return None
    label(study.version)
    label(study.oracle_version)
    require(callable(study.factory) and (study.oracle is None or callable(study.oracle)),
            'trusted scenario callbacks required')
    require(type(study.plans) is dict and 1<=len(study.plans)<=512,'invalid sequence count')
    schedule = []
    total = longest = 0
    for name,steps in study.plans.items():
        label(name)
        require(type(steps) is list and 1<=len(steps)<=64,'invalid sequence length')
        for step in steps:
            keys(step,('at','event'))
            require(type(step['at']) is int,'invalid time')
        require(all(x['at']<=y['at'] for x,y in zip(steps,steps[1:])),'clock moved backwards')
        require(len(canonical([study.initial,steps]))<=200_000,'oversized scenario')
        schedule.append(dict(name=name,steps=deepcopy(steps)))
        total += len(steps)
        longest = max(longest,len(steps))
    require(type(study.reduction) is int and 0<=study.reduction<=8192,'invalid reduction cost')
    return dict(version=study.version,oracle=study.oracle_version,initial=deepcopy(study.initial),
                schedule=schedule,reserve=total+longest+study.reduction,reduce=study.reduction)


def exercise(study, spec, log):
    """A journal entry is one complete trace with the actual number of event calls.
    Never rebuild live state from a partial recording. A hard interruption leaves
    a pending entry and requires a new run after the operator checks restoration.
    """
    details = spec['timeline']
    start = log.index
    initial = details['initial']
    tasks = details['schedule']
    revision = spec['request']['revision']
    def perform(name, steps, phase):
        def run():
            result = replay(study.factory,initial,steps,budget=len(steps),
                            oracle=study.oracle,revision=revision)
            require(result['calls']==len(steps),'changed event count')
            return result
        return log.call(phase,dict(scenario=name,steps=steps),run,units=len(steps))

    reports = []
    failure = None
    stop = None
    for task in tasks:
        name,steps = task['name'],task['steps']
        if stop:
            reports.append(dict(name=name,status='NOT_RUN',calls=0,reason=stop))
            continue
        row = perform(name,steps,'timeline')
        reports.append(dict(name=name,**row))
        if not row['restored']:
            stop = 'restore_failed'
        if row['status'] in ('FAIL','CANDIDATE') and failure is None:
            failure = name,steps,row

    confirmation = minimum = None
    if failure and not stop:
        name,steps,original = failure
        repeated = perform(name,steps,'timeline_replay')
        confirmed = (original['status']==repeated['status'] and
                     original['evidence']==repeated['evidence'] and repeated['restored'])
        confirmation = dict(name=name,reproduced=confirmed,original=original['evidence'],
                            repeat=repeated['evidence'],restored=repeated['restored'])
        if not repeated['restored']:
            stop = 'restore_failed'
        elif not confirmed:
            stop = 'unstable_trace'
        elif original['status']=='FAIL' and details['reduce']:
            # Same declared predicate only. An oracle must return None on
            # inadmissible prefixes. Never infer a proof from an omitted test.
            budget = details['reduce']
            best = list(range(len(steps)))
            trials = []
            complete = True
            found = False
            if len(steps)>10:
                complete = False
            else:
                for width in range(1,len(steps)):
                    unknown = skipped = False
                    for indices in combinations(range(len(steps)),width):
                        if 2*width>budget:
                            skipped = True
                            complete = False
                            break
                        part = [steps[i] for i in indices]
                        seen = perform(name,part,'timeline_reduce')
                        budget -= width
                        trials.append(dict(indices=list(indices),status=seen['status'],
                                           evidence=seen['evidence']))
                        if not seen['restored']:
                            stop = 'restore_failed'
                            complete = False
                            break
                        if seen['status']=='FAIL':
                            checked = perform(name,part,'timeline_reduce')
                            budget -= width
                            trials[-1].update(repeat=checked['evidence'],restored=checked['restored'])
                            if not checked['restored']:
                                stop = 'restore_failed'
                            elif checked['status']!='FAIL' or checked['evidence']!=seen['evidence']:
                                stop = 'unstable_trace'
                            else:
                                best,found = list(indices),True
                            complete &= not stop
                            break
                        unknown |= seen['status']!='PASS'
                    if found or stop or skipped:
                        break
                    complete &= not unknown
            minimum = dict(indices=best,steps=[steps[i] for i in best],trials=trials,
                           minimality='shortest_nonempty_subsequence' if complete else 'unknown',
                           calls=details['reduce']-budget)
    used = log.index-start
    require(used<=details['reserve'],'timeline exceeded its reservation')
    return dict(calls=used,results=reports,confirmation=confirmation,minimum=minimum,stop=stop,
                status='OBSERVED_PASS' if all(r['status']=='PASS' for r in reports) else 'HOLD')
