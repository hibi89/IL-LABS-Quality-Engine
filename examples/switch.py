"""Paired cyclic designs and multiple-signal recovery. Synthetic observations only."""
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from collections import defaultdict
from math import sqrt
from statistics import mean,stdev
import sys
from time import perf_counter

from quality_engine.sampling import proposals,_cyclic,_cover
from .paired import trial,save,summarize

SEEDS = range(1200,1350)
CAPS = (180,336,340,480,660)
MODES = ('mixed','double','same','exact','sparse')
METHODS = ('15-hull','15-serial','15-switch','15-switch0','15-switch12',
           '15-cyclic','15-switch-cyclic')


def coverage():
    for d in range(5,12):
        for key in ('projection','cyclic'):
            for t,n in ((3,12),(4,24)):
                subsets = [sum(1<<j for j in axes) for axes in combinations(range(d),t)]
                proposals.cache_clear()
                _cover.cache_clear()
                _cyclic.cache_clear()
                times,mins,avg = [],[],[]
                for i in SEEDS:
                    started = perf_counter()
                    points = proposals(d,key,812+20*i,n)
                    times.append((perf_counter()-started)*1000)
                    counts = [len({p&mask for p in points}) for mask in subsets]
                    mins.append(min(counts))
                    avg.append(mean(counts))
                    if key=='cyclic':
                        assert min(counts)==1<<t
                yield dict(d=d,method=key,t=t,n=n,replicates=len(SEEDS),
                           sets=len(subsets),minimum=min(mins),mean=round(mean(avg),5),target=1<<t,
                           first_ms=round(times[0],5),warm_ms=round(mean(times[1:]),5))


def evaluate(rep):
    out = []
    for d in (6,10):
        designs = [dict(changes=dict.fromkeys(range(d),True)) for _ in range(20)]
        def base(j,m):
            return 'ok',(),(m&3,)
        methods = ('7' if d==6 else 'random',)+METHODS
        for mode in MODES:
            caps = CAPS+(800,) if d==6 and mode=='exact' else CAPS
            out.extend(trial(rep,designs,base,[],20,methods,mode,caps,locality=True))
    return out


def contrasts(rows):
    groups = defaultdict(dict)
    for row in rows:
        key = (int(row['d']),row['mode'],row['method'],int(row['budget']))
        rep = int(row['rep'])
        assert rep not in groups[key]
        groups[key][rep] = row
    def rate(row):
        return int(row['found'])*100/int(row['total'])
    def paired(a,b):
        assert a.keys()==b.keys()
        delta = [rate(x)-rate(b[i]) for i,x in a.items()]
        return round(mean(delta),3),round(1.96*stdev(delta)/sqrt(len(delta)),3)
    for (d,mode,method,budget),group in groups.items():
        if method in ('7','random'):
            continue
        base = groups[d,mode,'15-hull',budget]
        reference = groups[d,mode,'7' if d==6 else 'random',480]
        delta,half = paired(group,base)
        control,bound = paired(group,reference)
        def avg(k,digits=2):
            convert = float if k=='cpu_ms' else int
            return round(mean(convert(x[k]) for x in group.values()),digits)
        yield dict(d=d,mode=mode,method=method,budget=budget,n=len(group),
                   pct=round(mean(map(rate,group.values())),3),vs_hull=delta,half95=half,
                   vs_reference480=control,half480=bound,min_calls=avg('minimum'),max_calls=avg('peak'),
                   switches=avg('switches'),cpu_ms=avg('cpu_ms',4),
                   hit95=sum(bool(x['at95']) for x in group.values()))


def main(folder):
    folder.mkdir(exist_ok=False)
    save(folder/'coverage.csv',coverage())
    print('coverage complete',flush=True)
    rows = []
    with ProcessPoolExecutor(2) as pool:
        for i,batch in enumerate(pool.map(evaluate,SEEDS),1):
            rows.extend(batch)
            if i%25==0:
                print(i,len(rows),flush=True)
    assert len(rows)==61200
    save(folder/'pairs.csv',rows)
    for d,reference in ((6,'7'),(10,'random')):
        items = [row for row in rows if row['d']==d]
        save(folder/('summary'+str(d)+'.csv'),summarize(items,reference))
    save(folder/'hull.csv',summarize(rows,'15-hull'))
    save(folder/'delta.csv',contrasts(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
