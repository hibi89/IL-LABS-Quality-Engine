"""Trusted, isolated recovery drills. A reply alone cannot establish durable state."""
from copy import deepcopy
from dataclasses import dataclass

from .contracts import canonical, decode_json, digest, keys, label, require


@dataclass(frozen=True)
class Recovery:
    """A fresh context manager per drill. Only perform(event) and reopen() are used."""
    version: str
    oracle_version: str
    initial: dict
    steps: list
    factory: object


def _receipt(value):
    keys(value, ('kind','point'))
    require(value['kind'] in ('APPLIED','REJECTED','CANCELLED','INTERRUPTED'),
            'unknown completion kind')
    return dict(kind=value['kind'], point=label(value['point']))


def _state(value):
    require(type(value) is dict and value and len(canonical(value)) <= 2_000_000,
            'expected a nonempty, bounded state projection')
    return digest(value)


def describe(study):
    require(type(study) is Recovery and callable(study.factory), 'trusted recovery factory required')
    require(type(study.steps) is list and 1 <= len(study.steps) <= 64, 'expected 1..64 steps')
    tasks = []
    names = set()
    for step in study.steps:
        keys(step, ('id','event','receipt','state'))
        name = label(step['id'])
        require(name not in names, 'duplicate checkpoint')
        names.add(name)
        tasks.append(dict(id=name, event=decode_json(canonical(step['event'])),
                          receipt=_receipt(step['receipt']), state_id=_state(step['state'])))
    require(len(canonical(tasks)) <= 200_000, 'oversized recovery exercise')
    return dict(version=label(study.version),oracle=label(study.oracle_version),
                initial_id=_state(study.initial),steps=tasks,reserve=1+2*len(tasks))


def _check(instance, task):
    # On a failed action a read-only probe can provide evidence. Never retry here.
    response = state = None
    try:
        response = _receipt(instance.perform(deepcopy(task['event'])))
    except Exception:
        pass
    try:
        state = _state(instance.reopen())
    except Exception:
        pass
    reply_matches = response == task['receipt'] if response else None
    state_matches = state == task['state_id'] if state else None
    if response is None:
        status,reason = 'HOLD','unknown_outcome'
    elif state is None:
        status,reason = 'HOLD','unreadable_state'
    elif not reply_matches and 'INTERRUPTED' in (response['kind'],task['receipt']['kind']):
        status,reason = 'HOLD','unverified_boundary'
    elif not reply_matches:
        status,reason = 'FAIL','unexpected_reply'
    elif not state_matches:
        status,reason = 'FAIL','unexpected_state'
    else:
        status,reason = 'PASS','confirmed'
    return dict(id=task['id'],status=status,reason=reason,response=response,
                reply_matches=reply_matches,state_matches=state_matches,
                state_id=state,expected_id=task['state_id'])


def _execute(factory, details):
    tasks = details['steps']
    trace = []
    first = None
    closed = entered = False
    verdict, reason = 'HOLD', 'setup_failed'
    try:
        with factory() as instance:
            entered = True
            reason = 'unreadable_initial'
            first = _state(instance.reopen())
            if first != details['initial_id']:
                reason = 'wrong_initial'
            else:
                reason = 'incomplete'
                for step in tasks:
                    row = _check(instance,step)
                    trace.append(row)
                    if row['status'] != 'PASS':
                        verdict,reason = row['status'],row['reason']
                        break
                else:
                    verdict,reason = 'PASS','confirmed'
        closed = True
    except Exception:
        if first is not None:
            reason = 'cleanup_failed'
    status = verdict if closed else 'HOLD'
    return dict(status=status,verdict=verdict,reason=reason,closed=closed,initial_id=first,
                calls=1+2*len(trace),actions=len(trace),probes=len(trace)+int(entered),
                not_run=[step['id'] for step in tasks[len(trace):]],trace=trace,
                evidence=digest([details,first,trace,closed,status,reason]))


def exercise(study, *, budget):
    """Standalone. Reserve a complete trace, charge only the operations attempted."""
    details = describe(study)
    require(type(budget) is int and details['reserve'] <= budget <= 8192,
            'reserve an initial probe and two calls per step')
    return _execute(study.factory,details)


def recorded(study, details, log):
    return log.call('recovery',dict(exercise_id=digest(details),reserve=details['reserve']),
                    lambda: _execute(study.factory,details),units=details['reserve'],measured=True)
