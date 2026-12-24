"""Evaluator-only injection before rejection or within a separately verified domain."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from random import Random
from statistics import mean,stdev
import sys
from time import perf_counter_ns,process_time_ns

from quality_engine.contracts import digest,require
from quality_engine.admission import Admission
from quality_engine.transfer import STRATEGIES
from .contrast import BUDGETS
from .paired import policy,save
from .time_exchange import peak_bytes

METHODS = ('random','pairwise','rotation','7','8','9','15-hull','nearD','combined',
           'census','confirm','isolate','eligible')
MODES = ('one','opposite','adjacent','any')
SCOPES = ('before','accepted')
REPS = range(9000,9150)


@lru_cache(maxsize=256)
def choices(mode,allowed):
    if mode=='one':
        return tuple((m,) for m in allowed)
    require(mode in MODES,'unsupported fault geometry')
    return tuple((a,b) for a,b in combinations(allowed,2) if mode=='any' or
                 (a^b).bit_count()==(6 if mode=='opposite' else 1))


def targets(rep,mode,scope,observed):
    """Four preassigned blocks. Infeasible sites stay in the full denominator."""
    require(scope in SCOPES and len(observed)==20,'invalid sample')
    rng = Random(801700+rep)
    selected = rng.sample(range(20),4)
    failed = set()
    empty = 0
    for j in selected:
        allowed = tuple(m for m in range(1,64) if scope=='before' or observed[j][m][0]=='ok')
        domain = choices(mode,allowed)
        if domain:
            failed.update((j,m) for m in rng.choice(domain))
        else:
            empty += 1
    width = 1 if mode=='one' else 2
    require(len(failed)==(4-empty)*width,'incorrect eligibility')
    return 4*width,failed,digest([selected,sorted(failed)])


def evaluate(rep,designs,observed,profiles,*,budgets=BUDGETS,methods=METHODS,additional=(),
             audit=None):
    require(len(designs)==len(observed)==20 and all(len(b['changes'])==6 for b in designs)
            and all(len(b)==64 and b[0][0]=='ok' and
                    all(v[0] in ('ok','rejected') for v in b) for b in observed),'wrong base')
    result = []
    for s,scope in enumerate(SCOPES):
        for k,mode in enumerate(MODES):
            total,failed,task = targets(rep,mode,scope,observed)
            offset = (rep+len(MODES)*s+k)%len(methods)
            for budget in budgets:
                for name in methods[offset:]+methods[:offset]:
                    paid = {}
                    found = []
                    def observe(j,m):
                        require((j,m) not in paid and 0<=j<20 and 0<=m<64,'reused probe')
                        if (j,m) in failed:
                            found.append(len(paid)+21)
                            value = ('error:Injected',('error:Injected',),())
                        else:
                            value = observed[j][m]
                        paid[j,m] = value[0]
                        return value
                    wall,cpu = perf_counter_ns(),process_time_ns()
                    run = policy(name,observe,designs,6,budget-20,812+20*rep,profiles)
                    elapsed,used = perf_counter_ns()-wall,process_time_ns()-cpu
                    require(len(paid)+20==budget and
                            list(paid)==[tuple(t[:2]) for t in run['trace']],'changed paid order')
                    detail = run.get('decision',{})
                    counts = Counter(paid.values())
                    if name in ('eligible','isolate',*Admission.designs):
                        require(counts['rejected']==detail['rejected'],'lost rejection')
                    def at(percent):
                        rank = (total*percent+99)//100
                        return found[rank-1] if len(found)>=rank else None
                    extra = {tag:detail.get(tag) for tag in ('census_stop','empty_at',
                             'empty_rejected','single_at','single_rejected','repeat_at',
                             'paid_confirm','paid_finish','paid_spread',*additional)}
                    if audit is not None:
                        extra.update(audit(name,detail))
                    result.append(dict(rep=rep,scope=scope,mode=mode,method=name,budget=budget,
                        total=total,feasible=len(failed),found=len(found),first=found[0] if found else None,
                        at80=at(80),at95=at(95),ok=counts['ok'],rejected=counts['rejected'],
                        paid=len(paid),initial=20,task=task,trace=digest(list(paid)),
                        pilot=detail.get('pilot_calls',0),transfer=int(detail.get('applied',False)),
                        wall_ns=elapsed,cpu_ns=used,peak=peak_bytes(),**extra))
    return result


def simulate(rep):
    designs = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]
    profiles = [[dict(shape=[1,0,0,0,0],history=dict(version=1,dimension=6,
                 stats={k:[100,70 if k=='holes' else 40] for k in STRATEGIES}))]]
    def row(j,m):
        if m & ((1 << (j%3))-1):
            return 'rejected',(),()
        return 'ok',(),(m&3,)
    return evaluate(rep,designs,[[row(j,m) for m in range(64)] for j in range(20)],profiles)


def rate(row):
    return 100*int(row['found'])/int(row['total'])


def effect(values):
    return (round(mean(values),5),round(1.96*stdev(values)/len(values)**.5,5) if len(values)>1 else None)


def validate(r):
    total,possible,found = (int(r[k]) for k in ('total','feasible','found'))
    expected = 4 if r['mode']=='one' else 8
    require(0<=found<=possible<=total==expected and possible%(total//4)==0,'bad denominator')
    if r['scope']=='before':
        require(possible==total,'unavailable before a rejection')
    paid,budget = int(r['paid']),int(r['budget'])
    require(0<=int(r['pilot'])<=paid and int(r['initial'])==20 and paid+20==budget and
            min(int(r['rejected']),int(r['ok']))>=0 and
            int(r['rejected'])+int(r['ok'])+found==paid,'wrong call totals')
    steps = []
    for key,hit in (('first',found>0),('at80',100*found>=80*total),('at95',found==total)):
        require(bool(r[key])==hit,'wrong time to target')
        if hit:
            steps.append(int(r[key]))
    require(steps==sorted(steps) and all(20<t<=budget for t in steps),'inconsistent cost to target')
    name = r['method']
    if name in ('eligible','isolate',*Admission.designs):
        require(r['census_stop'] in (None,'','small'),'unexpected loss of eligibility')
        for k in ('empty','single'):
            rejected = r[k+'_rejected']
            when = r[k+'_at']
            require(bool(when)==(rejected not in (None,'')), 'missing exclusion count')
            if when:
                require(64<=int(when)<=paid and 0<=int(rejected)<(63 if k=='single' else 64),
                        'unsupported block')
                require(name!='isolate' or int(rejected)==0, 'tainted isolated block')
    if name in ('census','confirm','eligible','isolate',*Admission.designs):
        require((r['census_stop']=='small')==(budget==180),'incorrect budget fallback')
        extra = sum(int(r[key] or 0) for key in ('paid_confirm','paid_finish','paid_spread'))
        require(0<=extra<=(paid-int(r['empty_at']) if r['empty_at'] else 0),'unsupported actions')


def summary(rows,reps=REPS,*,methods=METHODS,references=('7','confirm','combined','isolate'),extra=()):
    rows = list(rows)
    index = {}
    tasks = {}
    for r in rows:
        validate(r)
        ident = r['scope'],r['mode'],int(r['rep'])
        key = (*ident,int(r['budget']),r['method'])
        require(key not in index,'repeated trial')
        source = (int(r['feasible']),r['task'])
        require(tasks.setdefault(ident,source)==source,'changed fault set')
        index[key]=r
    expected = len(SCOPES)*len(MODES)*len(reps)*len(BUDGETS)*len(methods)
    require(len(index)==expected,'missing comparison')
    for scope in SCOPES:
        for mode in (*MODES,'pairMean'):
            modes = MODES[1:] if mode=='pairMean' else (mode,)
            for budget in BUDGETS:
                by_method = {}
                for method in methods:
                    series = [[index[scope,m,i,budget,method] for m in modes] for i in reps]
                    by_method[method] = [mean(map(rate,s)) for s in series]
                for method in methods:
                    own = [index[scope,m,i,budget,method] for m in modes for i in reps]
                    feasible = sum(int(r['feasible']) for r in own)
                    found = sum(int(r['found']) for r in own)
                    deltas = {}
                    for reference in references:
                        values = [x-y for x,y in zip(by_method[method],by_method[reference],strict=True)]
                        deltas['vs_'+reference],deltas['half95_'+reference] = effect(values)
                    def average(key):
                        values = [int(r[key]) for r in own if r[key] not in (None,'')]
                        return round(mean(values),4) if values else None
                    out = {}
                    for tag in ('first','at80','at95','empty_at','single_at','repeat_at'):
                        out[tag+'_n'] = sum(bool(r[tag]) for r in own)
                        out[tag+'_avg'] = average(tag)
                    yield dict(scope=scope,mode=mode,budget=budget,method=method,n=len(reps),
                        trials=len(own),total=sum(int(r['total']) for r in own),possible=feasible,found=found,
                        pct=round(mean(by_method[method]),5),
                        feasible_pct=round(100*found/feasible,5) if feasible else None,**deltas,**out,
                        unavailable=sum(r['census_stop']=='unavailable' for r in own),
                        rejected=average('rejected'),paid=sum(int(r['paid']) for r in own),
                        initial=sum(int(r['initial']) for r in own),
                        wall_ns=average('wall_ns'),cpu_ns=average('cpu_ns'),
                        peak=max(int(r['peak']) for r in own),**{k:average(k) for k in extra})


def measure(folder,reps,worker,workers=4,aggregate=summary):
    folder.mkdir(exist_ok=False)
    path = folder/'pairs.csv'
    with path.open('x',encoding='utf8',newline='') as stream, ProcessPoolExecutor(workers) as pool:
        for i,series in enumerate(pool.map(worker,reps),1):
            if i==1:
                writer = csv.DictWriter(stream,fieldnames=list(series[0]),lineterminator='\n')
                writer.writeheader()
            writer.writerows(series)
            if i%10==0:
                stream.flush()
                print(folder.name,i,i*len(series),flush=True)
    with path.open(encoding='utf8',newline='') as stream:
        save(folder/'summary.csv',aggregate(csv.DictReader(stream),reps))


if __name__=='__main__':
    measure(Path(sys.argv[1]),REPS,simulate)
