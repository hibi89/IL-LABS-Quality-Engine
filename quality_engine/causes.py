"""Bounded controlled interventions and order-preserving minimization."""
from copy import deepcopy
from itertools import combinations

from .contracts import canonical, digest, require
from .dependencies import impact


def reduce_case(test, control, failure, *, budget, scope, graph=None, _negative=None):
    """test(case) returns True for the SAME failure, False for a negative control,
    None for unavailable evidence. Each trial must start in the same isolated state.
    _negative is an internal lookup scoped to one deterministic campaign. It may
    certify a subset only. Control, initial failure and final replay always run.
    """
    require(type(budget) is int and 3<=budget<=8192,'reserve control, original and replay')
    require(isinstance(scope,dict) and set(scope)=={'revision','clock','state','oracle'},
            'provide a complete experiment scope')
    if type(control) is dict and type(failure) is dict:
        require(control.keys()==failure.keys(),'field sets differ')
        items = sorted(k for k in control if canonical(control[k])!=canonical(failure[k]))
        def build(changes):
            return {**control,**{k:failure[k] for k in changes}}
    elif type(control) is list and not control and type(failure) is list:
        items = list(range(len(failure)))
        def build(changes):
            return [failure[i] for i in changes]
    else:
        raise ValueError('use paired objects or an empty control and event list')
    require(len(items)<=256,'split large cases')
    scope_id = digest(scope)
    log, cache, reused = [], {}, []
    def observe(changes, phase):
        case = build(changes)
        key = digest([scope_id,case])
        if phase=='shrink' and key in cache:
            return cache[key]
        if phase=='shrink' and _negative is not None:
            reference = _negative(case)
            if reference is not None:
                reused.append(dict(changes=list(changes),case_id=key,evidence=reference))
                cache[key] = False
                return False
        if len(log)>=budget-int(phase!='replay'):
            return None
        try:
            value = test(deepcopy(case))
        except Exception:
            value = None
        require(value is None or type(value) is bool,'invalid oracle')
        log.append(dict(phase=phase,changes=list(changes),case_id=key,observed=value))
        cache[key] = value
        return value
    def finish(reason, best, minimality='unknown'):
        nodes = ['input:'+k for k in best if isinstance(k,str) and graph and 'input:'+k in graph['nodes']]
        return dict(reason=reason,case=build(best),changes=list(best),minimality=minimality,
                    calls=len(log),scope=scope_id,trials=log,
                    **({'reused':reused} if _negative is not None else {}),
                    impact=impact(graph,nodes) if nodes else None)
    base = observe([], 'control')
    if base is not False:
        return finish('failed_control' if base else 'unavailable_control',items)
    if observe(items,'original') is not True:
        return finish('unreproduced',items)
    best = list(items)
    minimality = 'unknown'
    if len(items)<=12:
        # Search by cardinality, including non-monotone predicates.
        certain = True
        for size in range(1,len(items)):
            success = False
            pending = False
            for subset in combinations(items,size):
                verdict = observe(subset,'shrink')
                if verdict:
                    best,success = list(subset),True
                    break
                pending |= verdict is None
            if success:
                break
            certain &= not pending
            if _negative is None and len(log)>=budget-1 and size<len(items)-1:
                certain = False
                break
        if certain:
            minimality = 'smallest_within_changes'
    else:
        # Deterministic chunk deletion, then check all single deletions.
        width = len(best)//2
        while width and len(log)<budget-1:
            i, certain = 0, True
            while i<len(best):
                subset = best[:i]+best[i+width:]
                verdict = observe(subset,'shrink')
                if verdict:
                    best = subset
                    i = 0
                    certain = True
                else:
                    certain &= verdict is not None
                    i += width
                if len(log)>=budget-1 and i<len(best):
                    certain = False
                    break
            if width==1 and certain:
                minimality = 'one_deletion'
            width //= 2
    if observe(best,'replay') is not True:
        return finish('unstable',best)
    return finish('reproduced',best,minimality)


def contrast(run, pairs, *, budget):
    """Within-stratum paired interventions. Avoid confusing pooled correlation with effect."""
    require(type(pairs) is list and pairs and type(budget) is int and 2*len(pairs)<=budget<=8192,
            'insufficient budget')
    for before,after in pairs:
        require(before.keys()==after.keys() and sum(canonical(before[k])!=canonical(after[k])
                for k in before)==1,'one change per pair')
    results = []
    for pair in pairs:
        values = []
        for case in pair:
            try:
                value = run(deepcopy(case))
            except Exception:
                value = None
            require(value is None or type(value) is bool,'expected a binary outcome')
            values.append(value)
        results.append(None if None in values else int(values[1])-int(values[0]))
    known = [v for v in results if v is not None]
    return dict(effects=results,calls=len(results)*2,unknown=len(results)-len(known),
                mean=sum(known)/len(known) if known else None,scope='provided pairs')
