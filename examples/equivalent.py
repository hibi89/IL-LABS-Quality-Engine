"""Synthetic paired comparisons. Only the evaluator knows the failure mechanism."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from statistics import mean,stdev
import sys
from time import perf_counter,process_time

from quality_engine.campaign import Adapter,_execute,plan
from quality_engine.contracts import digest
from quality_engine.equivalence import Equivalence
from quality_engine.explore import Rejected
from quality_engine.local_demo import request
from .paired import save
from .silent import Meter


KINDS = ('clean','one','two','shared','legitimate','missing')
ARMS = ('legacy','inferred','declared')
SIZES = (32,48,64)
REPS = range(1800,1950)


def fixture(rep,kind,arm,n):
    rng = Random(807001+rep)
    first,second = rng.sample(range(32),2)
    row = dict.fromkeys('abcdef',False)
    def run(i,x):
        position = sum(1<<k for k,name in enumerate('abcde') if x[name])
        if kind=='missing' and x['f'] and position==first:
            raise Rejected()
        affected = (kind=='shared' and position==first or
                    kind in ('one','two','legitimate') and x['f'] and
                    (position==first or kind=='two' and position==second))
        return {'data':[{'value':position*4+int(affected)}]}
    # "legitimate" intentionally violates the unqualified declaration.
    # It measures the cost of a wrong external assumption, not a product failure.
    pairs = dict(legacy=None,inferred=Equivalence(reserve=72),
                 declared=Equivalence(('f',),False,72))[arm]
    adapter = Adapter('paired','example1',arm,run,pairs=pairs)
    req = request(seed=812+20*rep,budget=n+76)|dict(adapter=adapter.name,count=1,
                    rows=[row],dimension=6,screen=n)
    return req,adapter


def study(rep,kind,arm,n):
    req,adapter = fixture(rep,kind,arm,n)
    spec,designs = plan(req,adapter)
    meter = Meter()
    t,c = perf_counter(),process_time()
    report = _execute(adapter,spec,designs,meter)
    wall,cpu = perf_counter()-t,process_time()-c
    assert report['status']=='HOLD' and meter.index<=req['budget']
    assert len({digest(key['input']) for _,key in meter.keys[1:n+1]})==n
    assert sum(meter.phases[x] for x in ('training','search','stability'))==n+1
    paired = report['pairs'] or {}
    proof = paired.get('reproduction') or {}
    panel = next((x for x in paired.get('panels',[]) if x['field']=='f'),{})
    alert = (panel.get('status') in ('FAIL','CANDIDATE') if paired else
             any(c['signals'] for c in report['cases']))
    return dict(rep=rep,kind=kind,arm=arm,screen=n,paid=n+1,
                order=digest([c['input_id'] for c in report['cases']]),
                answers=digest([c['observation_id'] for c in report['cases']]),
                alerted=int(alert),held=int(panel.get('status')=='HOLD'),
                compared=panel.get('compared',0),mismatches=panel.get('differences',0),
                other_alerts=sum(p['field']!='f' and p['status'] in ('CANDIDATE','FAIL')
                                 for p in paired.get('panels',[])),
                reproduced=int(proof.get('reason')=='reproduced'),
                minimal=int(proof.get('minimality')=='smallest_within_changes'),
                followup=meter.index-n-1,ms=round(wall*1000,4),cpu=round(cpu*1000,4))


def one(rep):
    rows = []
    for kind in KINDS:
        for n in SIZES:
            group = [study(rep,kind,arm,n) for arm in ARMS]
            assert len({(r['order'],r['answers']) for r in group})==1
            rows.extend(group)
    return rows


def summary(rows):
    index = {(int(r['rep']),r['kind'],r['arm'],int(r['screen'])):r for r in rows}
    if len(rows)!=len(index) or len(index)!=len(REPS)*len(KINDS)*len(ARMS)*len(SIZES):
        raise ValueError('wrong population')
    for kind in KINDS:
        for n in SIZES:
            a = [index[r,kind,'legacy',n] for r in REPS]
            for arm in ARMS:
                b = [index[r,kind,arm,n] for r in REPS]
                diff = []
                for x,y in zip(a,b):
                    if x['order']!=y['order'] or x['answers']!=y['answers'] or int(y['paid'])!=1+n:
                        raise ValueError('unmatched screening')
                    if not 0<=int(y['followup'])<=75 or not 0<=int(y['other_alerts'])<=5:
                        raise ValueError('unexpected cost or additional flag')
                    diff.append(100*(int(y['alerted'])-int(x['alerted'])))
                yield dict(kind=kind,screen=n,arm=arm,n=len(b),delta=round(mean(diff),4),
                           half95=round(1.96*stdev(diff)/len(b)**.5,4),
                           **{key:sum(int(r[key]) for r in b) for key in
                              ('alerted','reproduced','minimal','held','mismatches','other_alerts')},
                           **{key:round(mean(float(r[key]) for r in b),4) for key in
                              ('compared','followup','ms','cpu')})


def main(folder):
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(2) as pool:
        for i,chunk in enumerate(pool.map(one,REPS),1):
            rows.extend(chunk)
            if i%25==0:
                print(i,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
