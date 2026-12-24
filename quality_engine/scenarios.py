"""Deterministic local state machines with explicit virtual time and interleavings."""
from copy import deepcopy
from dataclasses import dataclass
from itertools import permutations

from .contracts import canonical, digest, require
from .explore import Rejected


@dataclass(frozen=True)
class Clock:
    now: int


def interleavings(left, right):
    """All order-preserving interleavings of two bounded lists of atomic steps."""
    require(type(left) is list and type(right) is list and len(left)+len(right)<=10,
            'split traces beyond ten steps')
    if not left or not right:
        yield left+right
        return
    for rest in interleavings(left[1:],right):
        yield [left[0]]+rest
    for rest in interleavings(left,right[1:]):
        yield [right[0]]+rest


def scenarios(event, other, *, boundary, retry, cancel, fail, recover, concurrent=()):
    """Inputs are opaque event data. The engine supplies schedule and clock only."""
    require(type(boundary) is int,'invalid clock')
    plans = {}
    def add(tag, events, at=boundary):
        plans[tag] = [dict(at=at+i,event=deepcopy(value)) for i,value in enumerate(events)]
    for i,seq in enumerate(permutations((event,other))):
        add('order'+str(i),seq)
    add('duplicate',[event,event])
    add('retry',[event,retry])
    add('cancel',[event,cancel,cancel])
    add('partial',[fail,recover,retry])
    for offset in (-1,0,1):
        add('boundary'+str(offset),[event],boundary+offset)
    if concurrent:
        for i,seq in enumerate(interleavings(*concurrent)):
            add('overlap'+str(i),seq)
    return plans


def replay(factory, initial, steps, *, budget, oracle=None, revision='local'):
    """A new local instance per trace. snapshot/restore must cover all mutable state.
    oracle(initial, transcript) returns True, False or None, after observation only.
    """
    require(type(steps) is list and type(budget) is int and 0<=len(steps)<=budget<=8192,
            'invalid trace budget')
    for step in steps:
        require(type(step) is dict and set(step)=={'at','event'} and type(step['at']) is int,
                'invalid timed event')
    require(all(x['at']<=y['at'] for x,y in zip(steps,steps[1:])),'clock moved backwards')
    require(len(canonical([initial,steps]))<=2_000_000,'trace too large')
    instance = factory(deepcopy(initial))
    trace = []
    restored = False
    state = 'UNASSESSED'
    reason = 'no_oracle'
    try:
        require(canonical(instance.snapshot())==canonical(initial),'wrong initial state')
        for step in steps:
            item = deepcopy(step)
            try:
                value = deepcopy(instance.apply(deepcopy(step['event']),Clock(step['at'])))
                canonical(value)
                item.update(status='ok',value=value)
            except Rejected:
                item.update(status='rejected')
            except Exception as exc:
                item.update(status='error:'+type(exc).__name__)
            item['state'] = deepcopy(instance.snapshot())
            canonical(item['state'])
            trace.append(item)
        if oracle is not None and trace:
            try:
                verdict = oracle(deepcopy(initial),deepcopy(trace))
                require(verdict is None or type(verdict) is bool,'invalid verdict')
                state = 'UNASSESSED' if verdict is None else ('PASS' if verdict else 'FAIL')
                reason = 'declared_oracle'
            except Exception:
                reason = 'oracle_error'
        elif any(x['status'].startswith('error:') for x in trace):
            state, reason = 'CANDIDATE','exception'
    finally:
        try:
            instance.restore(deepcopy(initial))
            restored = canonical(instance.snapshot())==canonical(initial)
        except Exception:
            restored = False
    return dict(initial=deepcopy(initial),revision=revision,trace=trace,calls=len(trace),
                evidence=digest([revision,initial,trace]),restored=restored,
                verdict=state,status=state if restored else 'HOLD',
                reason=reason if restored else 'restore_failed')


def exercise(factory, initial, plans, oracle, *, budget, revision):
    require(type(budget) is int and 0<=budget<=8192,'invalid campaign budget')
    results, used, stop = {}, 0, None
    for name, steps in plans.items():
        if stop or used+len(steps)>budget:
            results[name] = dict(status='NOT_RUN',reason=stop or 'budget',calls=0)
            continue
        result = replay(factory,initial,steps,budget=budget-used,
                        oracle=oracle,revision=revision)
        used += result['calls']
        results[name] = result
        if not result['restored']:
            stop = 'restore_failed'
    return dict(calls=used,results=results,remaining=budget-used,stop=stop)
