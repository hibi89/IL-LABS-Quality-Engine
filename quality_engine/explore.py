"""Bounded black-box exploration for trusted, isolated, deterministic callables."""
from collections import Counter, defaultdict, deque
from copy import deepcopy
from dataclasses import asdict
from datetime import date, timedelta
from decimal import Decimal, localcontext
from unicodedata import normalize
from .contracts import canonical
import re
from .discover import number
from .logic import LogicModel


class Rejected(Exception):
    """The product explicitly declined the input."""


def _day(x):
    if isinstance(x,str) and len(x)==10:
        try:
            return date.fromisoformat(x)
        except ValueError:
            pass
    return None


def _encode(x, value):
    if isinstance(x,str):
        return format(value,'f')
    return int(value) if type(x) is int else float(value)


def variants(x, column):
    if type(x) is bool:
        yield 'invert', not x
    elif _day(x):
        d=_day(x)
        for n in (1,-1,365,-365):
            try:
                yield 'day'+str(n), (d+timedelta(days=n)).isoformat()
            except OverflowError:
                pass
    elif number(x) is not None:
        d=number(x)
        step=Decimal(1).scaleb(min(0,d.as_tuple().exponent))
        with localcontext() as ctx:
            ctx.prec=50
            choices=[('next',d+step),('previous',d-step),('zero',Decimal(0)),
                     ('negative',-abs(d or step)),('scale',max(abs(d),Decimal(1))*10)]
        for name,v in choices:
            yield name,_encode(x,v)
    if isinstance(x,str):
        if x.strip():
            yield 'padding',' '+x.strip()+' '
            yield 'unicode',normalize('NFD',x)
        yield 'empty',''
    for v in column:
        if v!=x and v not in (None,'') and (x is None or type(v)==type(x)):
            yield 'observed',v
            break


def _validate(rows,budget):
    if type(budget) is not int or not 1<=budget<=2000:
        raise ValueError('budget must be 1..2000')
    if not isinstance(rows,list) or not 1<=len(rows)<=500 or not isinstance(rows[0],dict):
        raise ValueError('expected 1..500 starting records')
    if not 1<=len(rows[0])<=64:
        raise ValueError('expected 1..64 fields')
    for r in rows:
        if not isinstance(r,dict) or r.keys()!=rows[0].keys() or not all(
            type(k) is str and (v is None or type(v) in (bool,str,int,float))
            and len(str(v))<=1024 for k,v in r.items()):
            raise ValueError('use aligned scalar records')
        canonical(r)


def plan(rows,budget=120):
    """Round robin columns, families and seed rows. No application-specific names."""
    _validate(rows,budget)
    pool={}
    for k in sorted(rows[0]):
        column=[r[k] for r in rows]
        buckets=defaultdict(deque)
        for i,x in enumerate(column):
            seen={canonical(x)}
            for family,v in variants(x,column):
                key=canonical(v)
                if key not in seen:
                    seen.add(key)
                    buckets[family].append(dict(seed=i,field=k,family=family,value=v))
        # Spread families over different starting records instead of favouring row 0.
        for offset,q in enumerate(buckets.values()):
            q.rotate(-offset)
        pool[k]=deque(buckets.values())
    selected=[]
    while len(selected)<budget and any(pool.values()):
        for qs in pool.values():
            if qs and len(selected)<budget:
                q=qs.popleft()
                selected.append(q.popleft())
                if q:
                    qs.append(q)
    return selected


def _equivalent(a,b):
    if isinstance(a,str) and isinstance(b,str):
        return normalize('NFC',a.strip())==normalize('NFC',b.strip())
    if isinstance(a,list) and isinstance(b,list):
        return len(a)==len(b) and all(_equivalent(x,y) for x,y in zip(a,b))
    if isinstance(a,dict) and isinstance(b,dict):
        return a.keys()==b.keys() and all(_equivalent(v,b[k]) for k,v in a.items())
    return canonical(a)==canonical(b)


def _categorical(v):
    return type(v) is bool or (isinstance(v,str) and 0<len(v)<=48 and not
        (_day(v) or number(v) is not None or re.fullmatch(r'[a-fA-F0-9]{24,}',v)))


def _midpoint(a,b):
    if _day(a) and _day(b):
        return (date.fromordinal((_day(a).toordinal()+_day(b).toordinal())//2)).isoformat()
    x,y=number(a),number(b)
    if x is None or y is None or type(a)!=type(b):
        return a
    quantum=Decimal(1).scaleb(min(x.as_tuple().exponent,y.as_tuple().exponent,0))
    with localcontext() as ctx:
        ctx.prec=50
        return _encode(a,((x+y)/2).quantize(quantum))


def explore(run,rows,budget=120):
    """Call run(seed_index, record) on copies. One baseline per seed plus four calls per trial."""
    tasks=plan(rows,budget)
    calls=0
    def once(i,row):
        nonlocal calls
        calls+=1
        try:
            result=deepcopy(run(i,deepcopy(row)))
            if not isinstance(result,dict) or not all(type(k) is str for k in result):
                raise TypeError('adapter must return a JSON object')
            canonical(result)
            return 'ok',result
        except Rejected:
            return 'rejected',{}
        except Exception as exc:
            return 'error:'+type(exc).__name__,{}

    originals=[once(i,r) for i,r in enumerate(rows)]
    outputs={canonical(r):r for s,r in originals if s=='ok'}
    if not outputs:
        raise ValueError('no accepted baseline outputs')
    model=LogicModel(list(outputs.values()))
    prior=[set(model.inspect(r)['alerts']) if s=='ok' else set() for s,r in originals]
    active=deque(tasks)
    pending=deque()
    seen={(t['seed'],t['field'],canonical(t['value'])) for t in tasks}
    trials=[]
    edges=defaultdict(Counter)
    boundaries=[]
    proposed=set()
    missing=object()
    def cell(r,k):
        return canonical(r[k]) if k in r else missing
    # Reserve the last quarter for observed changes. Retain full breadth if none occur.
    while (active or pending) and len(trials)<budget:
        adaptive=pending and (not active or len(trials)>=max(len(rows[0]),budget*3//4))
        t=(pending if adaptive else active).popleft()
        i,k,v=t['seed'],t['field'],t['value']
        interval=t.pop('_interval',None)
        if interval:
            t['target']=interval[2]
        normalized=[]
        base=rows[i]
        changed={**base,k:v}
        a,b,c,d=[once(i,row) for row in (base,changed,changed,base)]
        effect,unstable,alerts=[],[],[]
        status='ok'
        if a[0]!='ok' or d[0]!='ok' or originals[i][0]!='ok':
            status='baseline_unavailable'
        elif b[0]!=c[0]:
            status='unstable'
        elif b[0]!='ok':
            status=b[0]
        if status=='ok':
            for field in sorted(set().union(a[1],b[1],c[1],d[1],originals[i][1])):
                x,y,z,w,ref=[cell(r[1],field) for r in (a,b,c,d,originals[i])]
                if x!=w or y!=z or x!=ref:
                    unstable.append(field)
                elif x!=y:
                    effect.append(field)
            if unstable:
                status='unstable'
            else:
                edges[k].update(effect)
                alerts=sorted(set(model.inspect(b[1])['alerts'])-prior[i])
                if effect and t['family'] in ('padding','unicode'):
                    normalized=[f for f in effect if f in a[1] and f in b[1]
                                and _equivalent(a[1][f],b[1][f])]
                    if set(effect)-set(normalized):
                        alerts.append('representation_difference')
                # Narrow an observed categorical transition. Each actual probe still
                # changes only the original field and is compared with the same seed.
                bracket=None
                if interval:
                    lo,hi,target=interval
                    bracket=(lo,v,target) if target in effect else (v,hi,target)
                elif effect and ((_day(v) and _day(base[k])) or
                                 (number(v) is not None and number(base[k]) is not None)):
                    candidates=[f for f in effect if f in a[1] and f in b[1] and
                                _categorical(a[1][f]) and _categorical(b[1][f])]
                    if candidates:
                        target=min(candidates,key=lambda f:(len(str(a[1][f]))+len(str(b[1][f])),f))
                        bracket=(base[k],v,target)
                if bracket:
                    lo,hi,target=bracket
                    mid=_midpoint(lo,hi)
                    tag=(i,k,canonical(mid))
                    if mid==lo or mid==hi:
                        boundaries.append(dict(seed=i,field=k,from_value=lo,to_value=hi,
                                               output=target,trial=len(trials)))
                    elif tag not in proposed and tag not in seen:
                        proposed.add(tag)
                        pending.append(dict(seed=i,field=k,value=mid,family='adaptive',
                                            parent=len(trials),_interval=bracket))
        if status.startswith('error:') or status in ('baseline_unavailable','unstable'):
            alerts.append(status)
        trials.append(dict(**t,status=status,effect=effect,unstable=unstable,alerts=alerts,normalized=normalized))
    return dict(scope='local_advisory',calls=calls,baseline=[s for s,_ in originals],
                trials=trials,boundaries=boundaries,edges={k:dict(v) for k,v in edges.items()},
                rules=[asdict(r) for r in model.rules], language_fields=sorted(model.languages))
