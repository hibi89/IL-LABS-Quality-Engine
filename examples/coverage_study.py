"""QE-W07. Evaluator-only fault generation and paired, fresh-budget trials."""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import combinations, product
from math import sqrt
from pathlib import Path
import platform
from random import Random
from statistics import mean, stdev
from time import perf_counter_ns, process_time_ns

from quality_engine.contracts import digest, pretty, require
from quality_engine.coverage_design import transform, code_sha
from quality_engine.coverage_audit import reference
from quality_engine.witness import probe_rows
from .paired import labels, policy, STRATEGIES, CAPS, ERROR
from .time_exchange import peak_bytes

NAMES = list("ABCDEFGH")
NEW = ("M","G","R","no-direction","no-axes")
OLD = ("random","pairwise","rotation","7","8","9")
REPS = range(12500,12650)


def mask(row):
    return sum(v<<i for i,v in enumerate(row))


@lru_cache(maxsize=1)
def base():
    return reference(NAMES)


def extend(rows, cap):
    def patterns(row):
        return set(combinations(enumerate(row),4))
    covered = set().union(*(patterns(r) for r in rows))
    for distance in [2,3]:
        for lead in product(range(2), repeat=4):
            if len(rows) == cap:
                return
            if sum(lead) == distance and not any(tuple(r[:4]) == lead for r in rows):
                row = max((list(lead+tail) for tail in product(range(2),repeat=4)),
                          key=lambda r:len(patterns(r)-covered))
                covered.update(patterns(row))
                rows.append(row)


def proposal(method, seed, cap, small):
    rng = Random(seed)
    fill = rng.sample(range(256),256)
    guess = dict.fromkeys(NAMES[:4],0)
    if method == "random":
        return fill[:cap]
    if method == "pairwise":
        rows = base()
    elif method == "W02":
        data = probe_rows([dict(zip(NAMES,r)) for r in base()],guess)
        rows = [[p[n] for n in NAMES] for p in data]
    else:
        if method == "no-axes":
            guess = dict.fromkeys(rng.sample(NAMES,4),0)
        if method == "no-direction":
            guess = {k:rng.randrange(2) for k in guess}
        _,rows = transform(dict(profile=method if method in ("G","R") else "M",
                                variables=NAMES, hypothesis=guess, baseline=[0]*8))
        if small and method == "R":
            extend(rows,cap)
    return list(dict.fromkeys([*map(mask,rows),*fill]))[:cap]


def record(rep, mode, cap, key, times, total, trace, wall, cpu):
    require(len(trace)==len(set(trace)) and len(trace) == cap, "invalid paid trace")
    times = sorted(times)
    return dict(rep=rep, mode=mode, budget=cap, method=key, found=len(times), total=total,
                first=times[0] if times else None, at95=times[(95*total+99)//100-1]
                if 100*len(times)>=95*total else None, trace_id=digest(trace),
                wall_ns=perf_counter_ns()-wall, cpu_ns=process_time_ns()-cpu, peak=peak_bytes())


def small_trials(rep):
    rng = Random(907001+rep)
    one = 1<<rng.randrange(4)
    free = sum(1<<i for i in rng.sample(range(8),4))
    truth = dict(known=(15,one), wrong=(23,one if one<8 else 16),
                 blind=(free,rng.randrange(256)&free), extra=(31,one|16),
                 d2=(15,rng.choice([3,5,6,9,10,12])), d3=(15,15^one),
                 exact8=(255,rng.randrange(256)))
    for cap in (8,12,16):
        for key in ("random","pairwise","W02",*NEW):
            for mode,(axes,bits) in truth.items():
                wall,cpu = perf_counter_ns(),process_time_ns()
                trace = proposal(key,812+20*rep,cap,True)
                hits = [i for i,m in enumerate(trace,1) if m&axes == bits]
                yield record(rep,mode,cap,key,hits[:1],1,trace,wall,cpu)


def large(rep, mode, cap, key):
    n,d = 20,8
    seed = 812+20*rep
    designs = [dict(changes=dict.fromkeys(range(d),True)) for _ in range(n)]
    history = [[dict(shape=[1,0,0,0,0], history=dict(version=1,dimension=d,
                stats={k:[100,70 if k=="holes" else 40] for k in STRATEGIES}))]]
    def normal(j,m):
        return "ok",(),(m&3,)
    faults = labels(rep,n,d,mode,normal)
    table = defaultdict(list)
    for j,index,axes,bits,_ in faults:
        table[j].append((index,axes,bits))
    wall,cpu = perf_counter_ns(),process_time_ns()
    trace,found = [],{}
    for j in range(n):
        normal(j,0)
        trace.append((j,"training"))
    def observe(j,m):
        trace.append((j,m))
        flags = []
        for index,axes,bits in table[j]:
            if m&axes == bits:
                found.setdefault((j,index),len(trace))
                flags.append(ERROR if mode=="sparseRandom" else ERROR+str(index))
        return (flags[0],flags,()) if flags else normal(j,m)
    if key in OLD:
        policy(key,observe,designs,d,cap-n,seed,history)
    else:
        plans = [proposal(key,seed+j,(cap-n)//n,False) for j in range(n)]
        for col in zip(*plans):
            for j,m in enumerate(col):
                observe(j,m)
    return record(rep,mode,cap,key,found.values(),len(faults),trace,wall,cpu)


def trials(rep):
    return list(small_trials(rep))+[large(rep,mode,cap,key) for mode in ("mixed","sparseRandom")
                                   for cap in CAPS for key in (*OLD,*NEW)]


def aggregate(rows):
    groups = defaultdict(dict)
    for r in rows:
        group = groups[r["mode"],r["budget"],r["method"]]
        require(r["rep"] not in group, "duplicate trial")
        group[r["rep"]] = r
    def rate(r):
        return 100*r["found"]/r["total"]
    for (mode,cap,key),group in groups.items():
        require(group.keys()==set(REPS),"incomplete group")
        ref = groups[mode,cap,"7" if cap in CAPS else "pairwise"]
        diffs = [rate(r)-rate(ref[i]) for i,r in group.items()]
        metrics = {}
        for field in ("first","at95","wall_ns","cpu_ns"):
            values = [r[field] for r in group.values() if r[field] is not None]
            metrics[field] = round(mean(values),3) if values else None
            metrics[field+"_missing"] = len(group)-len(values)
        yield dict(mode=mode,budget=cap,method=key,n=len(group),pct=round(mean(map(rate,group.values())),3),
                   delta=round(mean(diffs),3),half95=round(1.96*stdev(diffs)/sqrt(len(group)),3),
                   peak=max(r["peak"] for r in group.values()),**metrics)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",required=True,type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    fingerprint = digest([code_sha(),Path(__file__).read_text(encoding="utf-8"),
                          Path(__file__).with_name("paired.py").read_text(encoding="utf-8")])
    rows = []
    with ProcessPoolExecutor(max_workers=3) as pool:
        for batch in pool.map(trials,REPS):
            rows.extend(batch)
    summary = list(aggregate(rows))
    for name,data in [("trials",rows),("summary",summary),
                      ("environment",dict(code=fingerprint,python=platform.python_version(),
                                          system=platform.platform(), trials=len(rows)))]:
        with (args.out/(name+".json")).open("x",encoding="utf-8") as handle:
            handle.write(pretty(data))


if __name__ == "__main__":
    main()
