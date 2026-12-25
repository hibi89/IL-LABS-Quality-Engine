"""Evaluator only. Keep this module, labels and complete tables outside the planner."""
from collections import Counter
import csv
from math import sqrt
from pathlib import Path
from random import Random
from statistics import mean, stdev
from time import perf_counter, process_time

from quality_engine.adaptive import schedule
from quality_engine.allocation import allocate
from quality_engine.sampling import sample
from quality_engine.census import MODES as CENSUS
from quality_engine.confirmation import MODES as CONFIRM, Eligible
from quality_engine.admission import Admission
from quality_engine.selective import screen
from quality_engine.sequential import sequential_screen, RULES
from quality_engine.transfer import prior, STRATEGIES

CAPS = (180,340,480,660)
CORE = ('random','pairwise','rotation','7','8','9','10','11','projection','15')
ABLATE = ('10-local','10-fixed-size',*('10-'+r for r in RULES if r!='value'),
          '11-uniform','11-lifetime','11-no-gain','unrotated','halton','orthogonal',
          'rare','subspace','sensitive','no-focus','15-rare','15-sensitive')
ERROR = 'error:Injected'


def policy(key, observe, designs, d, calls, seed, products):
    n = len(designs)
    args = (observe,n,d,calls,seed)
    if key in ("auto","auto-no-boundary","auto-no-second","auto-no-rare"):
        from quality_engine.routing import route
        return route(*args,boundary=key!="auto-no-boundary",rare=key!="auto-no-rare",
                     second=key!="auto-no-second")
    if key == '7':
        return schedule(*args)
    if key == '8':
        weights = prior([[r['history'] for r in p] for p in products],d)
        return schedule(*args,bias=weights)
    if key == '9':
        return screen(observe,designs,d,calls,seed,products)
    if key == '10' or key.startswith('10-'):
        rule = key[3:] if key[3:] in RULES else 'value'
        return sequential_screen(observe,designs,d,calls,seed,products,rule=rule,
                                 early=key!='10-fixed-size',spread=key!='10-local')
    if key in ('round4','round8'):
        return sample(*args,diversity=True,hull=True,lookahead=int(key[-1]))
    if key in ('group4','group8','group-auto'):
        return sample(*args,diversity=True,hull=True,
                      batch={'group4':4,'group8':8,'group-auto':'adaptive'}[key])
    if key in ('close','unrelated','opposite','revisit','combined','witness','bounded'):
        return sample(*args,diversity=True,hull=True,sweep=8,neighbors=d,contrast=key)
    if key in CENSUS or key in CONFIRM or key in Eligible.designs or key in Admission.designs:
        return sample(*args,diversity=True,hull=True,sweep=8,neighbors=d,census=key)
    if key in ('near0','near1','near3','nearD'):
        return sample(*args,diversity=True,hull=True,sweep=8,neighbors=d if key=='nearD' else int(key[-1]))
    if key in ('15-cyclic','15-switch','15-switch0','15-switch12','15-switch-cyclic'):
        method = 'cyclic' if key.endswith('cyclic') else 'projection'
        passes = {'15-cyclic':None,'15-switch0':0,'15-switch12':12}.get(key,1)
        return sample(*args,method=method,diversity=True,hull=True,sweep=passes)
    if key=='15-serial':
        return sample(*args,serial=True)
    if key=='15-defer':
        # In 6 dimensions a hit now postpones the block behind every unhit one.
        if d!=6:
            raise ValueError('defer experiment requires six axes')
        return sample(*args,followup=64)
    if key=='18':
        return allocate(*args,bias=products['bias'])
    if key == '11' or key.startswith('11-'):
        return allocate(*args,reclaim=key!='11-uniform',window=None if key=='11-lifetime' else 40,
                        coverage=key!='11-no-gain')
    method = {'15-hull':'projection','15-diverse':'projection','15':'projection','15-rare':'rare','15-sensitive':'sensitive',
              'no-focus':'sensitive'}.get(key,key)
    return sample(*args,method=method,reclaim=key.startswith('15'),focus=key!='no-focus',
                  diversity=key in ('15-diverse','15-hull'),hull=key=='15-hull')


def labels(rep, n, d, mode, base):
    """Unreachable strata stay in the denominator, with feasibility reported."""
    rng = Random(807001+rep)
    faults = []
    if mode in ('sparsePair','sparseNear','sparseRandom'):
        if n<5:
            raise ValueError('need five blocks')
        full = (1<<d)-1
        for j in rng.sample(range(n),n//5):
            m = rng.randrange(1<<d)
            offset = (1<<rng.randrange(d) if mode=='sparseNear' else
                      rng.randrange(1,1<<d) if mode=='sparseRandom' else full)
            faults.extend(((j,0,full,m,3),(j,1,full,m^offset,3)))
        return faults
    if mode in ('sparse','sparse4','sparse5','sparseExact'):
        width = {'sparse':3,'sparse4':4,'sparse5':5,'sparseExact':d}[mode]
        if n<5 or d<width:
            raise ValueError('not enough blocks or axes')
        for j in rng.sample(range(n),n//5):
            mask = sum(1<<k for k in rng.sample(range(d),width))
            kind = {'sparse':1,'sparse4':2,'sparse5':4,'sparseExact':3}[mode]
            faults.append((j,0,mask,rng.randrange(1<<d)&mask,kind))
        return faults
    for j in range(n):
        for ordinal in range(2 if mode in ('double','same') else 1):
            kind = (rep+j+ordinal)%4
            width,on = ((3,3),(3,2),(4,2),(d,d//2))[kind]
            if mode == 'exact':
                width = d
                kind = 3
            for _ in range(10000):
                axes = rng.sample(range(d),width)
                mask = sum(1<<i for i in axes)
                target = rng.randrange(1<<d) if mode=='exact' else sum(1<<i for i in axes[:on])
                if mode!='valid' or any(m&mask==target and base(j,m)[0]=='ok' for m in range(1<<d)):
                    break
            else:
                mask,target = 0,1
            faults.append((j,ordinal,mask,target,kind))
    return faults


def trial(rep, designs, base, products, training, methods, mode='mixed', caps=CAPS, *, locality=False, neighborhood=False, contrasts=False, census=False, confirmation=False):
    n = len(designs)
    d = len(designs[0]['changes'])
    seed = 812+20*rep
    faults = labels(rep,n,d,mode,base)
    conditions = [[] for _ in designs]
    for j,index,mask,target,kind in faults:
        conditions[j].append((index,mask,target,kind))
    for budget in caps:
        if not training < budget <= training+n*(1<<d):
            raise ValueError('unsupported total budget')
        for key in methods:
            seen, detected = set(), {}
            paid_trace = []
            def observe(j,m):
                if (j,m) in seen:
                    raise AssertionError('duplicate call')
                seen.add((j,m))
                if census:
                    paid_trace.append((j,m))
                normal = base(j,m)
                flags = []
                if mode!='valid' or normal[0]=='ok':
                    for index,mask,target,kind in conditions[j]:
                        if m&mask == target:
                            flags.append(ERROR if mode in ('same','sparsePair','sparseNear','sparseRandom') else ERROR+str(index))
                            detected.setdefault((j,index),(training+len(seen),kind))
                return (flags[0],flags,()) if flags else normal
            start, cpu = perf_counter(), process_time()
            result = policy(key,observe,designs,d,budget-training,seed,products)
            seconds, elapsed = perf_counter()-start, process_time()-cpu
            assert len(seen)+training == budget and len(result['trace']) == len(seen)
            times = sorted(t for t,k in detected.values())
            strata = Counter(k for t,k in detected.values())
            decision = result.get('decision',{})
            def reach(percent):
                count = (len(faults)*percent+99)//100
                return times[count-1] if len(times)>=count else None
            extra = {}
            if neighborhood:
                extra.update(probes=decision.get('probes',0),reused=decision.get('reused',0),
                             switched_at=decision.get('switched_at'),mixed5=strata[4])
            if contrasts:
                extra.update({name:decision.get(name,0) for name in
                              ('contrast_calls','contrast_reused','contrast_pending','weighted','windows')})
            if census:
                from quality_engine.contracts import digest
                if paid_trace != [tuple(row[:2]) for row in result['trace']]:
                    raise ValueError('trace differs from paid observation order')
                extra.update(paid=len(paid_trace), training=training, trace_id=digest(paid_trace),
                             task_id=digest(faults))
                extra.update({name:decision.get(name) for name in
                              ('clean_block','empty_at','repeat_at','census_stop','census_stop_at',
                               'census_reused','census_pending','paid_scan','paid_opposite',
                               'paid_adjacent','paid_cover','paid_finish','paid_spread')})
            if confirmation:
                extra.update({k:decision.get(k) for k in
                              ('single_at','single_block','chosen','paid_confirm')})
            if locality:
                trace = result['trace']
                extra['switches'] = sum(t[0]!=u[0] for t,u in zip(trace,trace[1:]))
            yield dict(rep=rep,mode=mode,d=d,method=key,budget=budget,total=len(faults),**extra,
                       feasible=sum(bool(f[2]) for f in faults),found=len(times),
                       positive3=strata[0],mixed3=strata[1],mixed4=strata[2],exact=strata[3],
                       first=times[0] if times else None,at80=reach(80),at95=reach(95),
                       pilot=decision.get('pilot_calls',0),use=int(decision.get('applied',False)),
                       stop=decision.get('reason',''),peak=max(result['per_block']),
                       minimum=min(result['per_block']),replay_ms=round(1000*seconds,4),
                       cpu_ms=round(1000*elapsed,4))


def save(path, rows):
    rows = iter(rows)
    first = next(rows)
    with Path(path).open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(first),lineterminator='\n')
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(rows)


def summarize(rows, reference='7'):
    groups = {}
    for row in rows:
        ident = (row['d'],row['mode'],row['budget'],row['method'])
        group = groups.setdefault(ident,{})
        if row['rep'] in group:
            raise ValueError('duplicate replicate')
        group[row['rep']] = row
    for (d,mode,budget,key),group in groups.items():
        control = groups[d,mode,budget,reference]
        if group.keys()!=control.keys():
            raise ValueError('incomplete pairs')
        def rate(r):
            return 100*int(r['found'])/int(r['total'])
        diff = [rate(x)-rate(control[k]) for k,x in group.items()]
        def avg(field):
            values = [float(x[field]) for x in group.values() if x[field] not in (None,'')]
            return round(mean(values),4) if values else None
        n = len(group)
        yield dict(d=d,mode=mode,budget=budget,method=key,n=n,
                   found=sum(int(x['found']) for x in group.values()),
                   total=sum(int(x['total']) for x in group.values()),
                   feasible=sum(int(x['feasible']) for x in group.values()),
                   pct=round(mean(map(rate,group.values())),3),delta=round(mean(diff),3),
                   half95=round(1.96*stdev(diff)/sqrt(n),3) if n>1 else None,
                   **{k:avg(k) for k in ('positive3','mixed3','mixed4','exact','first','at80','at95',
                                         'pilot','use','peak','minimum','replay_ms','cpu_ms')},
                   reached80=sum(bool(x['at80']) for x in group.values()),
                   reached95=sum(bool(x['at95']) for x in group.values()))


def synthetic(rep, d, mode, methods):
    designs = [dict(changes=dict.fromkeys(range(d),True)) for _ in range(20)]
    def base(j,m):
        return 'ok',(),(m&3,)
    products = [[dict(shape=[1,0,0,0,0], history=dict(version=1,dimension=d,
                 stats={k:[100,70 if k=='holes' else 40] for k in STRATEGIES}))]]
    return list(trial(rep,designs,base,products,20,methods,mode))
