"""Bounded two-level experiments on isolated local callbacks, with subset witnesses."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
from math import sin, cos, tau, sqrt
from random import Random

from .contracts import canonical
from .explore import Rejected, variants, _validate, _day, number
from .logic import LogicModel


def blocks(rows, count=10, dimension=6, seed=0):
    _validate(rows, count)
    if not 2 <= dimension <= 8 or dimension > len(rows[0]):
        raise ValueError('need 2..8 distinct dimensions')
    rng=Random(seed)
    columns={k:[x[k] for x in rows] for k in sorted(rows[0])}
    indices=list(range(len(rows)))
    rng.shuffle(indices)
    use=Counter()
    for n in range(min(count,len(indices))):
        i=indices[n]
        choices={}
        for k,col in columns.items():
            old=rows[i][k]
            opts=[(name,v) for name,v in variants(old,col)
                  if canonical(v)!=canonical(old) and name not in ('padding','unicode')]
            if not opts:
                continue
            preferred=[x for x in opts if x[0]!='empty']
            if number(old) is not None or _day(old):
                near=[x for x in preferred if x[0] in ('next','previous','day1','day-1')]
                if near and rng.random()<.55:
                    preferred=near
            choices[k]=rng.choice(preferred or opts)[1]
        if len(choices)<dimension:
            continue
        keys=sorted(choices,key=lambda k:(use[k],rng.random()))[:dimension]
        use.update(keys)
        yield dict(index=i,changes={k:choices[k] for k in keys})


def point(base, changes, mask):
    return {**base,**{k:v for j,(k,v) in enumerate(changes.items()) if mask & (1<<j)}}


def subsets(mask):
    bits=[1<<i for i in range(mask.bit_length()) if mask & (1<<i)]
    for n in range(len(bits)+1):
        for group in combinations(bits,n):
            yield sum(group)


def minimize(mask, reproduces):
    """Smallest cardinality inside mask. None from the predicate means unknown."""
    if type(mask) is not int or not 0 <= mask < 256:
        raise ValueError('at most eight bits')
    unknown=[]
    for m in subsets(mask):
        ok=reproduces(m)
        if ok is None:
            unknown.append(m)
        elif ok:
            return dict(mask=m,exact=not any(x.bit_count()<m.bit_count() for x in unknown))
    return dict(mask=None,exact=not unknown)


def rotate(v, planes):
    v=list(v)
    for i,j,angle in planes:
        a,b=v[i],v[j]
        c,s=cos(angle),sin(angle)
        v[i],v[j]=c*a-s*b,s*a+c*b
    return v


def projections(mask,d,t):
    return {(axes,tuple((mask>>j)&1 for j in axes)) for axes in combinations(range(d),t)}


def order(d, method, seed, budget):
    if not 2<=d<=8 or not 1<=budget<=2**d:
        raise ValueError('invalid dimension or budget')
    if method in ('controlled_rotation','controlled_pairwise'):
        controls=[0]+[1<<j for j in range(d)]
        others=order(d,method[11:],seed,min(1<<d,budget+len(controls)))
        return (controls+[v for v in others if v not in controls])[:budget]
    rng=Random(seed)
    items=list(range(1<<d))
    rng.shuffle(items)
    if method=='layered':
        # All controls and exact pairs, then cover the remaining 111 projection.
        front=sorted((m for m in items if m.bit_count()<=2),key=int.bit_count)
        if (1<<d)-1 not in front:
            front.append((1<<d)-1)
        if budget<=len(front):
            return front[:budget]
        extra=order(d,'rotation',seed,min(1<<d,budget+len(front)))
        return (front+[m for m in extra if m not in front])[:budget]
    if method=='by_degree':
        return sorted(items,key=int.bit_count)[:budget]
    if method=='random':
        return items[:budget]
    if method=='pairwise':
        pairs={m:projections(m,d,2) for m in items}
        covered=set()
        result=[]
        for _ in range(budget):
            m=max(items,key=lambda j:len(pairs[j]-covered))
            result.append(m)
            covered.update(pairs[m])
            items.remove(m)
        return result
    if method not in ('rotation','unrotated'):
        raise ValueError('unknown method')
    # Compose Givens rotations in all coordinate planes; sample orthants.
    axes=list(combinations(range(d),2))
    rng.shuffle(axes)
    planes=[(a,b,tau*rng.random()) for a,b in axes]
    if method=='unrotated':
        planes=[]
    phase=[rng.random() for _ in range(d)]
    freq=[sqrt(p) for p in (2,3,5,7,11,13,17,19)[:d]]
    result=[]
    for t in range(budget*32):
        v=rotate([cos(tau*(phase[j]+t*freq[j])) for j in range(d)],planes)
        m=sum(1<<i for i,x in enumerate(v) if x>=0)
        if m not in result:
            result.append(m)
            if len(result)==budget:
                return result
    return (result+[x for x in items if x not in result])[:budget]


def invoke(run,i,row):
    try:
        y=deepcopy(run(i,deepcopy(row)))
        if not isinstance(y,dict) or not all(isinstance(k,str) for k in y):
            raise TypeError('expected a JSON object')
        canonical(y)
        return 'ok',y
    except Rejected:
        return 'rejected',{}
    except Exception as exc:
        return 'error:'+type(exc).__name__,{}


def collect(run,rows,count=10,dimension=6,seed=0):
    """Shared factorial reference. One actual execution per point plus seed training."""
    plans=list(blocks(rows,count,dimension,seed))
    if not plans or len(plans)*2**dimension>8192:
        raise ValueError('empty design or over 8192 points')
    base=[invoke(run,i,x) for i,x in enumerate(rows)]
    known={canonical(y):y for s,y in base if s=='ok'}
    model=LogicModel(list(known.values()))
    calls=len(rows)
    results=[]
    for spec in plans:
        i=spec['index']
        x=rows[i]
        statuses=[]
        signals=[]
        values=[]
        for m in range(1<<dimension):
            s,y=invoke(run,i,point(x,spec['changes'],m))
            calls+=1
            statuses.append(s)
            values.append(y)
            signals.append(set(model.inspect(y)['alerts']) if s=='ok' else
                           ({s} if s.startswith('error:') else set()))
        if statuses[0]!='ok' or base[i][0]!='ok' or canonical(base[i][1])!=canonical(values[0]):
            raise ValueError('baseline unavailable or unstable')
        new=[sorted(v-signals[0]) for v in signals]
        results.append(dict(**spec,status=statuses,alerts=new,values=values))
    return results,calls


def witnesses(block, masks=None):
    """Minimal changes in output categories; numeric interactions use finite differences."""
    from decimal import Decimal, localcontext
    from .explore import _categorical
    values=block['values']
    found=[]
    for m in (range(1,len(values)) if masks is None else masks):
        if m.bit_count()<2:
            continue
        subs=list(subsets(m))
        if any(block['status'][j]!='ok' for j in subs):
            continue
        for k in sorted(set.intersection(*(set(values[j]) for j in subs))):
            xs=[values[j][k] for j in subs]
            if all(_categorical(v) for v in xs):
                if xs[-1]!=xs[0] and all(v==xs[0] for v in xs[:-1]):
                    found.append(dict(mask=m,field=k,kind='switch',old=xs[0],new=xs[-1]))
            elif all(number(v) is not None for v in xs):
                with localcontext() as ctx:
                    ctx.prec=60
                    diff=sum((number(v)*(-1)**((m^j).bit_count()) for j,v in zip(subs,xs)), Decimal(0))
                if diff:
                    found.append(dict(mask=m,field=k,kind='mixed',difference=str(diff)))
    return found


def minimal_signals(block):
    result=[]
    for m,flags in enumerate(block['alerts']):
        for flag in flags:
            def matches(j):
                if flag in block['alerts'][j]:
                    return True
                return False if block['status'][j]=='ok' else None
            witness=minimize(m,matches)
            if m==witness['mask']:
                result.append(dict(**witness,signal=flag))
    return result


def search(run,rows,method='rotation',budget=16,count=10,dimension=6,seed=0):
    """Live search. Charge all reduction and replay calls separately from screening."""
    designs=list(blocks(rows,count,dimension,seed))
    if not designs or len(designs)*2**dimension>8192:
        raise ValueError('empty design or over 8192 points')
    initial=[invoke(run,i,x) for i,x in enumerate(rows)]
    model=LogicModel(list({canonical(y):y for s,y in initial if s=='ok'}.values()))
    results=[]
    calls=Counter(training=len(rows))
    for n,design in enumerate(designs):
        i,changes=design['index'],design['changes']
        if initial[i][0]!='ok':
            raise ValueError('invalid baseline')
        before=set(model.inspect(initial[i][1])['alerts'])
        cache={}
        outputs={}
        def probe(mask,phase):
            if mask in cache and phase!='replay':
                return cache[mask]
            calls[phase]+=1
            s,y=invoke(run,i,point(rows[i],changes,mask))
            flags=(set(model.inspect(y)['alerts'])-before if s=='ok' else
                   ({s} if s.startswith('error:') else set()))
            if phase!='replay':
                cache[mask]=(s,flags)
                outputs[mask]=y
            return s,flags
        requests=order(dimension,method,seed+n,budget)
        for m in requests:
            probe(m,'screen')
        hits=[]
        for m in requests:
            for signal in sorted(cache[m][1]):
                def matches(j):
                    s,flags=probe(j,'reduce')
                    return True if signal in flags else (False if s=='ok' else None)
                result=minimize(m,matches)
                mask=result['mask']
                if any(h['mask']==mask and h['signal']==signal for h in hits):
                    continue
                consistent=True
                for j in subsets(mask):
                    original=probe(j,'reduce')
                    if probe(j,'replay')!=original:
                        consistent=False
                hits.append(dict(**result,signal=signal,origin=m,repeated=consistent,
                                 minimal=result['exact'] and consistent))
        # Report only interactions with every required control observed.
        complete=[m for m in requests if all(j in cache for j in subsets(m))]
        evidence=dict(values=outputs,status={j:pair[0] for j,pair in cache.items()})
        results.append(dict(**design,screened=requests,hits=hits,
                            interactions=witnesses(evidence,complete),
                            outcomes=dict(Counter(cache[j][0] for j in requests))))
    return dict(scope='local_advisory',calls=dict(calls),blocks=results)


def benchmark(blocks, budgets=(8,16,22,23,32), repeats=30, seed=0):
    """Replay precomputed responses. Scheduling has no access to observed outcomes."""
    if not blocks or not 1<=repeats<=200:
        raise ValueError('need blocks and 1..200 repeats')
    d=len(blocks[0]['changes'])
    if not 3<=d<=8 or any(len(b['changes'])!=d or len(b['values'])!=1<<d for b in blocks):
        raise ValueError('expected equal full cubes of dimension 3..8')
    certificates=[{w['mask'] for w in witnesses(b)} for b in blocks]
    flags=[{j for j,row in enumerate(b['alerts']) if row} for b in blocks]
    # All three-way patterns, including mixed positive/negative assignments.
    pairs=[projections(m,d,2) for m in range(1<<d)]
    triples=[projections(m,d,3) for m in range(1<<d)]
    import math
    if not budgets or any(type(b) is not int or not 1<=b<=1<<d for b in budgets):
        raise ValueError('invalid budgets')
    table=[]
    triggered={}
    for method in ['pairwise','rotation','random','controlled_pairwise','controlled_rotation','unrotated','by_degree','layered']:
        schedules=[order(d,method,seed+i,max(budgets)) for i in range(len(blocks)*repeats)]
        for budget in budgets:
            score=Counter()
            for r in range(repeats):
                for i,b in enumerate(blocks):
                    sample=schedules[r*len(blocks)+i][:budget]
                    chosen=set(sample)
                    score['pairs']+=len(set().union(*(pairs[m] for m in sample)))
                    score['triples']+=len(set().union(*(triples[m] for m in sample)))
                    score['flagged_blocks']+=bool(flags[i]&chosen)
                    score['witness_points']+=len(certificates[i]&chosen)
                    # Base + all subsets of a witness are needed to establish it.
                    score['verified']+=sum(set(subsets(m))<=chosen for m in certificates[i])
                    # Full replay of a synthetic exception at a three-way conjunction.
                    # Score all C(d,3) triggers separately. No product failure implied.
                    for trigger in (sum(1<<j for j in js) for js in combinations(range(d),3)):
                        hit=next((m for m in sample if m&trigger==trigger),None)
                        if hit is None:
                            continue
                        if (hit,trigger) in triggered:
                            score['injected']+=1
                            score['extra']+=len(triggered[hit,trigger]-chosen)
                            continue
                        seen=set()
                        def simulated(m):
                            seen.add(m)
                            return m&trigger==trigger
                        reduced=minimize(hit,simulated)
                        if reduced['mask']!=trigger or not reduced['exact']:
                            raise ValueError('inconsistent reduction')
                        score['injected']+=1
                        triggered[hit,trigger]=seen
                        score['extra']+=len(seen-chosen)
            n=len(blocks)*repeats
            def rate(k,total):
                return round(100*score[k]/total,2) if total else None
            table.append(dict(method=method,budget=budget,
                pair_pct=rate('pairs',n*math.comb(d,2)*4),
                triple_pct=rate('triples',n*math.comb(d,3)*8),
                witness_pct=rate('witness_points',sum(map(len,certificates))*repeats),
                verified_pct=rate('verified',sum(map(len,certificates))*repeats),
                flag_pct=rate('flagged_blocks',sum(bool(f) for f in flags)*repeats),
                injection_pct=rate('injected',n*math.comb(d,3)),
                mean_extra=round(score['extra']/score['injected'],2) if score['injected'] else None))
    return table
