"""QE-W07D1 paired study. All labels and scoring stay on the evaluation side."""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from itertools import islice
from math import sqrt
from pathlib import Path
import platform
from random import Random
from statistics import mean, stdev
from time import perf_counter_ns, process_time_ns
from uuid import uuid4

from quality_engine.adaptive import _orders, _patterns
from quality_engine.contracts import canonical, digest, pretty, read, require
from quality_engine.coverage_design import code_sha
from quality_engine.coverage_screen import _template, screen
from quality_engine.selective import match
from quality_engine.transfer import prior
from .coverage_study import proposal
from .paired import labels, policy, STRATEGIES, CAPS, ERROR
from .time_exchange import peak_bytes


REPS = range(15000,15150)
MODES = ("mixed","shifted","double","same","silent","exact","gated",
         "sparseRandom","sparseNear","sparsePair","sparseExact")
CHEAP = {c*7//10:c for c in CAPS}
LIMITS = tuple(sorted((*CAPS,*CHEAP)))
OPTIONS = {"balanced":{}, "no-middle":{"middle":False}, "flip":{"flip":True},
           "flat":{"reallocate":False}, "no-finish":{"finish":False},
           "no-contrast":{"contrasts":False}, "no-revisit":{"revisit":False},
           "no-diverse":{"diverse":False}}
N,D = 20,8


def methods(mode):
    keys = ["7","M","balanced"]
    if mode=="mixed":
        keys.extend(("random","pairwise","rotation","8","9","15","combined"))
        keys.extend(k for k in OPTIONS if k!="balanced")
    if mode.startswith("sparse"):
        keys.extend(("no-contrast","no-revisit"))
    if mode in ("double","same"):
        keys.append("no-diverse")
    if mode in ("shifted","exact","silent"):
        keys.extend(("no-middle","flip"))
    if mode in ("shifted","gated"):
        keys.append("no-finish")
    return keys


GRID = tuple((mode,cap,key) for mode in MODES for cap in LIMITS for key in methods(mode))


def task(rep,mode):
    base = "mixed" if mode in ("shifted","silent","gated") else mode
    faults = labels(rep,N,D,base,None)
    if mode=="shifted":
        rng = Random(287601+rep)
        faults = [(j,i,a,b^(rng.randrange(256)&a),k) for j,i,a,b,k in faults]
    return faults


def select(key,observe,designs,limit,seed,history):
    """The only boundary to the scheduler. Never pass it a label, mode or truth table."""
    if key in OPTIONS:
        return screen(observe,N,D,limit,seed,**OPTIONS[key])
    if key!="M":
        return policy(key,observe,designs,D,limit,seed,history)
    rows = [proposal("M",seed+j,(limit+N-1)//N,False) for j in range(N)]
    trace = []
    for j,m in islice((pair for col in zip(*rows) for pair in enumerate(col)),limit):
        observe(j,m)
        trace.append((j,m))
    return dict(trace=trace)


def trial(rep, mode, cap, key):
    seed = 812+20*rep
    designs = [dict(changes=dict.fromkeys(range(D),True)) for _ in range(N)]
    history = [[dict(shape=[1,0,0,0,0],history=dict(version=1,dimension=D,
                stats={k:[100,70 if k=="holes" else 40] for k in STRATEGIES}))]]
    faults = task(rep,mode)
    table = defaultdict(list)
    for j,index,axes,bits,_ in faults:
        table[j].append((index,axes,bits))
    def normal(m):
        return "ok",(),(m&3,)
    def rejected(m):
        return mode=="gated" and m&3==2
    trace,found = [],{}
    rejects = 0
    setup = None
    def observe(j,m):
        nonlocal rejects,setup
        if setup is None:
            setup = perf_counter_ns()-trained
        trace.append((j,m))
        if rejected(m):
            rejects += 1
            return "rejected",(),()
        flags = []
        for index,axes,bits in table[j]:
            if m&axes == bits:
                found.setdefault((j,index),N+len(trace))
                if mode!="silent":
                    common = mode in ("same","sparsePair","sparseNear","sparseRandom")
                    flags.append(ERROR if common else ERROR+str(index))
        return (flags[0],flags,()) if flags else normal(m)
    start,cpu = perf_counter_ns(),process_time_ns()
    for _ in range(N):
        normal(0)
    trained = perf_counter_ns()
    result = select(key,observe,designs,cap-N,seed,history)
    wall,elapsed = perf_counter_ns()-start,process_time_ns()-cpu
    require(len(trace)==cap-N and len(set(trace))==len(trace) and
            all(0<=j<N and 0<=m<256 for j,m in trace), "bad paid trace")
    require(trace==[tuple(t[:2]) for t in result["trace"]], "wrong call order")
    # Only this post-processor has access to all the labels and paid selections.
    times = sorted(found.values())
    reachable = sum(mode!="gated" or not (a&3==3 and b&3==2) for _,_,a,b,_ in faults)
    transfer = None
    if key in ("8","9"):
        # Standalone planning micro-measurement. Actual transfer is already in wall.
        started = perf_counter_ns()
        if key=="8":
            prior([[r["history"] for r in p] for p in history],D)
        else:
            match(history,designs,D)
        transfer = perf_counter_ns()-started
    t95 = (95*len(faults)+99)//100
    return dict(rep=rep,mode=mode,budget=cap,method=key,task_id=digest(faults),
                trace_id=digest(trace),found=len(found),total=len(faults),reachable=reachable,
                rejected=rejects,first=times[0] if times else None,at95=times[t95-1]
                if len(times)>=t95 else None,training=N,paid=len(trace),
                wall_ns=wall,cpu_ns=elapsed,training_ns=trained-start,setup_ns=setup,
                transfer_ns=transfer,pilot=result.get("decision",{}).get("pilot_calls",0),
                peak=peak_bytes())


def trials(rep):
    cold = []
    for key in ("7","balanced"):
        for cache in (_orders,_patterns,_template):
            cache.cache_clear()
        cold.append(trial(rep,"mixed",180,key))
    sequence = list(GRID)
    Random(400012+rep).shuffle(sequence)
    return dict(rep=rep,cold=cold,rows=[trial(rep,*case) for case in sequence])


def environment():
    sources = {name:Path(__file__).with_name(name).read_text(encoding="utf8")
               for name in ("paired.py","coverage_study.py","coverage_screen_study.py","time_exchange.py")}
    return dict(study="QE-W07D1",code=code_sha(),runner=digest(sources),grid=digest(GRID),
                python=platform.python_version(),system=platform.platform(),reps=list(REPS))


def validate(data,rep):
    require(data["rep"]==rep and len(data["rows"])==len(GRID), "missing rows")
    expected = {m:task(rep,m) for m in MODES}
    tasks = {m:digest(v) for m,v in expected.items()}
    groups = {(r["mode"],r["budget"],r["method"]):r for r in data["rows"]}
    require(groups.keys()==set(GRID), "wrong methods")
    require([r["method"] for r in data["cold"]]==["7","balanced"], "missing cold run")
    for r in [*data["rows"],*data["cold"]]:
        mode,cap,key = r["mode"],r["budget"],r["method"]
        require(rep==r["rep"] and r["task_id"]==tasks[mode] and
                r["total"]==len(expected[mode]) and 0<=r["found"]<=r["reachable"]<=r["total"],
                "wrong task")
        require(r["training"]==N and r["paid"]+N==cap and 0<=r["rejected"]<=cap-N
                and (mode=="gated" or r["rejected"]==0), "wrong charge")
        require((r["first"] is not None)==bool(r["found"]) and
                (r["at95"] is not None)==(100*r["found"]>=95*r["total"]) and
                all(v is None or N<v<=cap for v in (r["first"],r["at95"])), "wrong cost")
    for r in data["cold"]:
        ref = groups["mixed",180,r["method"]]
        require(all(r[k]==ref[k] for k in ("mode","budget","trace_id","found","first","at95")),
                "cold trace drift")
    return data

def aggregate(rows, reps=REPS):
    groups = defaultdict(dict)
    for r in rows:
        g = groups[r["mode"],r["budget"],r["method"]]
        require(r["rep"] not in g, "duplicate trial")
        g[r["rep"]] = r
    for group in groups.values():
        require(group.keys()==set(reps), "incomplete trial")
    def pct(r):
        return 100*r["found"]/r["total"]
    def compare(ref,group):
        diffs = [pct(group[rep])-pct(ref[rep]) for rep in reps]
        return round(mean(diffs),4),round(1.96*stdev(diffs)/sqrt(len(diffs)),4)
    for mode,cap,key in sorted(groups):
        g = groups[mode,cap,key]
        ref = groups[mode,cap,"7"]
        delta,width = compare(ref,g)
        saving = (None,None)
        if cap in CHEAP and (mode,CHEAP[cap],"7") in groups:
            saving = compare(groups[mode,CHEAP[cap],"7"],g)
        values = list(g.values())
        metrics = {}
        for name in ("first","at95","wall_ns","cpu_ns","training_ns","setup_ns",
                     "transfer_ns","pilot"):
            field = [r[name] for r in values if r[name] is not None]
            metrics[name] = round(mean(field),3) if field else None
            if name in ("first","at95"):
                metrics[name+"_missing"] = len(values)-len(field)
        yield dict(mode=mode,budget=cap,method=key,n=len(g),pct=round(mean(map(pct,values)),4),
                   delta=delta,half95=width,saved_delta=saving[0],saved_half95=saving[1],
                   found=sum(r["found"] for r in values),total=sum(r["total"] for r in values),
                   reachable=sum(r["reachable"] for r in values),rejected=sum(r["rejected"] for r in values),
                   peak=max(r["peak"] for r in values),**metrics)


def write_new(path,blob):
    # Each worker gets one immutable repetition. A crash may leave a .part
    # file which is never read or included in the aggregate.
    tmp = path.with_suffix("."+uuid4().hex+".part")
    with tmp.open("xb") as f:
        f.write(blob)
    try:
        path.hardlink_to(tmp)
    finally:
        tmp.unlink()


def part(root,rep):
    return root/f"rep-{rep}.json"


def compute(args):
    root,rep,stamp = args
    data = validate(trials(rep),rep)
    write_new(part(root,rep),canonical(dict(stamp=stamp,id=digest(data),data=data)))
    return rep


def restore(root,rep,stamp):
    path = part(root,rep)
    require(not path.is_symlink(),"invalid checkpoint")
    receipt = read(path)
    require(receipt["stamp"]==stamp and receipt["id"]==digest(receipt["data"]),
            "stale or damaged checkpoint")
    return validate(receipt["data"],rep)


def write_table(path, rows):
    from io import StringIO
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream,list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    content = stream.getvalue().encode("utf8")
    if path.exists():
        require(not path.is_symlink() and path.read_bytes()==content,"summary drift")
    else:
        write_new(path,content)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--workers",type=int,choices=(1,2,3,4),default=3)
    args = parser.parse_args()
    root = args.out
    require(not root.is_symlink(),"invalid study folder")
    manifest = environment()
    stamp = digest(manifest)
    if args.resume:
        require(read(root/"environment.json")==manifest,"study version changed")
    else:
        root.mkdir(parents=True)
        write_new(root/"environment.json",pretty(manifest).encode("utf8"))
    require(all(p in {part(root,i) for i in REPS} for p in root.glob("rep-*.json")),
            "unexpected repetition")
    todo = []
    for rep in REPS:
        if part(root,rep).exists():
            restore(root,rep,stamp)
        else:
            todo.append((root,rep,stamp))
    if todo:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for rep in pool.map(compute,todo):
                print("complete",rep,flush=True)
    for key in ("rows","cold"):
        rows = (r for rep in REPS for r in restore(root,rep,stamp)[key])
        summary = list(aggregate(rows))
        require(len(summary)==(len(GRID) if key=="rows" else 2), "missing group")
        write_table(root/(key+".csv"),summary)
    print("verified",len(REPS),"repetitions",len(GRID),"groups",stamp)


if __name__ == "__main__":
    main()

