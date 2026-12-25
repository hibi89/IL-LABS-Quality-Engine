"""Frozen, evaluator-only paired trials for adaptive routing."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from statistics import mean,stdev
from math import sqrt

from quality_engine.contracts import canonical,digest,read,require
from .coverage_screen_study import (CAPS, CHEAP, MODES, aggregate, environment, task,
                                    trial, write_new, write_table)

REPS=range(22000,22150)


def methods(mode,cap):
    yield from ("7","balanced","auto")
    if cap in CAPS:
        if mode in ("mixed","sparseRandom"):
            yield from ("random","pairwise","rotation","8","9","combined")
        yield from ("auto-no-second","auto-no-boundary","auto-no-rare")


GRID=tuple((m,b,k) for m in MODES for b in (*CAPS,*CHEAP)
           if b in CAPS or m in ("mixed","exact") for k in methods(m,b))


def validate(rows,rep):
    require(len(rows)==len(GRID) and {(r["mode"],r["budget"],r["method"]) for r in rows}==set(GRID),
            "missing or repeated conditions")
    tasks={m:task(rep,m) for m in MODES}
    ids={m:digest(t) for m,t in tasks.items()}
    for r in rows:
        m=r["mode"]
        require(r["rep"]==rep and r["task_id"]==ids[m] and r["total"]==len(tasks[m])
                and 0<=r["found"]<=r["reachable"]<=r["total"],"wrong task")
        require(r["training"]==20 and r["paid"]+20==r["budget"] and
                (r["first"] is None)==(r["found"]==0) and
                (r["at95"] is None)==(100*r["found"]<95*r["total"]),"incorrect calls")


def compute(args):
    root,rep,stamp=args
    order=list(GRID)
    Random(701+rep).shuffle(order)
    rows=[trial(rep,*entry) for entry in order]
    validate(rows,rep)
    write_new(root/f"{rep}.json",canonical(dict(stamp=stamp,rows=rows,id=digest(rows))))
    return rep


def collect(root,stamp):
    for rep in REPS:
        path=root/f"{rep}.json"
        require(not path.is_symlink(),"invalid receipt")
        record=read(path)
        rows=record["rows"]
        require(record["stamp"]==stamp and record["id"]==digest(rows),"wrong checkpoint")
        validate(rows,rep)
        yield from rows


def summary(rows,reps=REPS):
    records={(r["mode"],r["budget"],r["method"],r["rep"]):r for r in rows}
    def pct(m,b,k,i):
        r=records[m,b,k,i]
        return 100*r["found"]/r["total"]
    for r in aggregate(rows,reps):
        m,b,k=r["mode"],r["budget"],r["method"]
        diff=[pct(m,b,k,i)-pct(m,b,"balanced",i) for i in reps]
        yield dict(r,vs_balanced=round(mean(diff),4),
                   balanced_half95=round(1.96*stdev(diff)/sqrt(len(diff)),4))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--workers",type=int,choices=range(1,5),default=3)
    parser.add_argument("--resume",action="store_true")
    args=parser.parse_args()
    root=args.out
    require(not root.is_symlink(),"invalid path")
    meta=dict(environment(),study="routing-1",reps=list(REPS),grid=digest(GRID),
              study_code=digest(Path(__file__).read_text(encoding="utf8")))
    stamp=digest(meta)
    if args.resume:
        require(read(root/"meta.json")==meta,"changed code or settings")
    else:
        root.mkdir(parents=True)
        write_new(root/"meta.json",canonical(meta))
    todo=[(root,i,stamp) for i in REPS if not (root/f"{i}.json").exists()]
    if todo:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for i in pool.map(compute,todo):
                print("complete",i,flush=True)
    report=list(summary(list(collect(root,stamp))))
    require(len(report)==len(GRID),"incomplete report")
    write_table(root/"summary.csv",report)
    print("verified",len(report),len(REPS),stamp)


if __name__=="__main__":
    main()
