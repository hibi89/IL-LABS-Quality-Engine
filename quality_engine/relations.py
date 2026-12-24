"""Advisory relational inference on disjoint numeric intervention records."""
from fractions import Fraction
from itertools import combinations

from .contracts import digest, require
from .discover import number


def _points(rows):
    require(type(rows) is list and len(rows) <= 256,'expected at most 256 samples')
    result = []
    for row in rows:
        require(type(row) is dict and 'id' in row and type(row['id']) is str and row['id'],'missing sample id')
        def get(k):
            x = number(row.get(k))
            return Fraction(x) if x is not None else None
        result.append((row['id'],get('x'),get('y'),get('inverse'),row.get('group')))
    return result


def _tests(rows, kind, param):
    data = [(i,x,y,z) for i,x,y,z,_ in rows if x is not None and y is not None]
    if kind in ('ratio','constant','conservation','roundtrip'):
        for i,x,y,z in data:
            if kind=='ratio':
                yield (i,), y==x*param
            elif kind=='constant':
                yield (i,), y==param
            elif kind=='conservation':
                yield (i,), x+y==param
            elif z is not None:
                yield (i,), z==x
        return
    for (i,x,y,_),(j,u,v,_) in combinations(data,2):
        if x==u:
            if kind=='invariant':
                yield (i,j), y==v
            continue
        if kind=='monotone':
            yield (i,j), (x-u)*(y-v)*param >= 0
        elif kind=='symmetry' and x==-u:
            yield (i,j), y==v*param
        elif kind=='period' and abs(x-u)==param:
            yield (i,j), y==v
        elif kind=='scale' and (x==2*u or u==2*x):
            yield (i,j), y*u==v*x
        elif kind=='translation':
            yield (i,j), y-v==x-u


def _propose(data):
    pairs = [(x,y) for _,x,y,_,_ in data if x is not None and y is not None]
    candidates = [('roundtrip',None),('invariant',None),('scale',2),('translation',1)]
    if len(set(x for x,y in pairs))<3:
        return []
    if len(set(y for x,y in pairs))==1:
        candidates.append(('constant',pairs[0][1]))
    else:
        candidates += [('monotone',1),('monotone',-1),('symmetry',1),('symmetry',-1)]
        candidates += [('period',d) for d in range(1,13)]
        candidates.append(('conservation',sum(pairs[0])))
        candidates.append(('ratio',next(y/x for x,y in pairs if x)))
    return candidates


def infer(training, validation, minimum=3):
    """x,y = observed input and output on one controlled slice, inverse = observed reverse.
    'group' is an optional categorical condition. IDs must be independent across splits.
    """
    train, test = _points(training), _points(validation)
    require(type(minimum) is int and 3<=minimum<=128,'invalid support')
    require(len({p[0] for p in train+test})==len(train)+len(test),'reused sample id')
    groups = {g for *_,g in train if isinstance(g,str)}
    require(len(groups)<=16,'too many strata')
    reports = []
    for group in [None]+(sorted(groups) if len(groups)>1 else []):
        a,b = [[p for p in rows if group is None or p[-1]==group] for rows in (train,test)]
        for kind,value in _propose(a):
            evidence = list(_tests(a,kind,value))
            if len(evidence)<minimum or not all(ok for _,ok in evidence):
                continue
            checks = list(_tests(b,kind,value))
            failures = [ids for ids,ok in checks if not ok]
            distinct = {i for ids,_ in checks for i in ids}
            training_x = {x for _,x,y,_,_ in a if x is not None and y is not None}
            heldout_x = {x for i,x,_,_,_ in b if i in distinct}
            new_x = heldout_x-training_x
            absent = sum(x is None or y is None or (kind=='roundtrip' and z is None)
                         for _,x,y,z,_ in b)
            insufficient = (len(checks)<minimum or len(distinct)<minimum or
                            len(heldout_x)<minimum or (kind!='invariant' and len(new_x)<minimum))
            status = ('REFUTED' if failures else 'HOLD' if insufficient or absent
                      else 'SUPPORTED')
            reports.append(dict(kind=kind,parameter=str(value) if value is not None else None,
                                condition=group,training=len(evidence),checked=len(checks),
                                validation_rows=len(distinct),missing=len(b)-len(distinct),
                                new_inputs=len(new_x),unavailable=absent,
                                counterexamples=failures[:8],contradictions=len(failures),
                                status=status,uncertainty='finite controlled sample'))
    return dict(source='inferred',scope='one numeric slice',rules=reports,
                training_id=digest(training),validation_id=digest(validation),
                status='CANDIDATES' if reports else 'UNASSESSED')


def probe(run, xs, *, reverse=None, budget=128, split):
    """Acquire numeric evidence from trusted local callbacks, counting reverse calls."""
    require(type(xs) is list and 1<=len(xs)<=256 and type(split) is int and 0<split<len(xs)
            and type(budget) is int and len(xs)*(1+int(reverse is not None))<=budget<=512,
            'invalid experiment budget or split')
    rows, calls, errors = [], 0, []
    for i,x in enumerate(xs):
        row = dict(id=str(i),x=x)
        try:
            calls += 1
            row['y'] = run(x)
            if reverse is not None:
                calls += 1
                row['inverse'] = reverse(row['y'])
        except Exception as exc:
            errors.append((i,type(exc).__name__))
        rows.append(row)
    return dict(calls=calls,errors=errors,**infer(rows[:split],rows[split:]))

def violates(rule, reference, point):
    """Compare a new point against a supported rule, returning True, False or None.
    Only checks involving this point count. Unmatched pairs carry no evidence.
    """
    require(rule.get('status')=='SUPPORTED','rule has not been validated')
    if rule['condition'] is not None:
        if rule['condition']!=point.get('group'):
            return None
        reference = [r for r in reference if r.get('group')==rule['condition']]
    data = _points(reference+[point])
    require(len({p[0] for p in data})==len(data),'repeated reference identifier')
    param = rule['parameter']
    value = Fraction(param) if param is not None else None
    checks = [ok for ids,ok in _tests(data,rule['kind'],value) if point['id'] in ids]
    return not all(checks) if checks else None
