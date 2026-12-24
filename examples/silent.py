"""Evaluator-only comparison of binary screens and integer interventions."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from math import sqrt
from pathlib import Path
from random import Random
from statistics import mean,stdev
import sys
from time import perf_counter,process_time

from quality_engine.campaign import Adapter, plan, _execute
from quality_engine.local_demo import request
from .paired import save


class Meter:
    """No durability in this in-memory experiment. Production uses the SQLite journal."""
    def __init__(self):
        self.index = 0
        self.phases = Counter()
        self.keys = []

    def call(self,phase,request,callback):
        self.index += 1
        self.phases[phase] += 1
        self.keys.append((phase,request))
        return callback()


def scenario(seed, kind, probes):
    # One varying integer and five switches. The engine receives neither the
    # point nor the hidden conjunction. The oracle runs only after acquisition.
    rng = Random(seed)
    base = dict(a=10,**dict.fromkeys('bcdef',False))
    point = 10+rng.choice((-1,1))*rng.randint(1,12)
    group = rng.sample(sorted(base),3)
    def active(row):
        if kind=='point':
            return row['a']==point
        if kind=='interaction':
            return all(row[k]!=base[k] for k in group)
        return False
    def expected(row):
        return 2*row['a']+100*int(kind=='step' and row['a']>=18)
    def run(i,row):
        return dict(z=expected(row)+int(active(row)))
    def judge(i,row,y):
        return y['z']==expected(row)
    adapter = Adapter('numeric','v1','spec-v1',run,judge,numeric_axes=probes)
    req = request(seed=seed)|dict(adapter='numeric',count=1,rows=[base],
                                  dimension=6,screen=46-18*probes)
    return req,adapter,active


def run_case(seed, kind, probes):
    req,adapter,active = scenario(seed,kind,probes)
    meter = Meter()
    start,cpu = perf_counter(),process_time()
    spec,designs = plan(req,adapter)
    report = _execute(adapter,spec,designs,meter)
    seconds,used = perf_counter()-start,process_time()-cpu
    assert meter.index<=req['budget']
    cost = meter.index-meter.phases['reproduction']
    assert cost<=47
    first = next((i for i,(phase,key) in enumerate(meter.keys[:cost],1)
                  if active(key['input'])),None)
    assert (first is not None)==bool(report['counts'].get('FAIL'))
    minimum = report.get('minimum')
    return dict(seed=seed,kind=kind,arm='probe' if probes else 'binary',
                paid=cost,reproduction=meter.phases['reproduction'],first=first,
                found=int(first is not None),flagged=int(any(x['signals'] for x in report['cases'])),
                inferred=int(bool((report['intervention'] or {}).get('flagged_inputs'))),
                reproduced=int(bool(minimum and minimum['reason']=='reproduced')),
                ms=round(1000*seconds,4),cpu=round(used*1000,4))


def repetition(r):
    return [run_case(2041+r,k,p) for k in ('point','interaction','step','clean') for p in (0,1)]


def summary(rows):
    for k in ('point','interaction','step','clean'):
        a,b = [[r for r in rows if r['kind']==k and r['arm']==m] for m in ('binary','probe')]
        assert [x['seed'] for x in a]==[x['seed'] for x in b]==list(range(2041,2191))
        for field in ('found','flagged','inferred','reproduced','paid','reproduction','ms','cpu'):
            scale = 100 if field in ('found','flagged','inferred','reproduced') else 1
            diff = [scale*(y[field]-x[field]) for x,y in zip(a,b)]
            yield dict(kind=k,metric=field,n=len(a),
                       binary=round(scale*mean(x[field] for x in a),4),
                       probe=round(scale*mean(x[field] for x in b),4),
                       delta=round(mean(diff),4),half95=round(1.96*stdev(diff)/sqrt(len(a)),4))


def main(path):
    path.mkdir(exist_ok=False)
    with ProcessPoolExecutor(2) as pool:
        rows = [row for group in pool.map(repetition,range(150)) for row in group]
    save(path/'pairs.csv',rows)
    save(path/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
