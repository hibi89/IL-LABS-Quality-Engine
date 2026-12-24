"""Block switching overhead under deterministic clean inputs and injected conditions."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean
import sys

from .paired import CAPS,trial,summarize,save,policy

METHODS = ('15-hull','group4','group8','group-auto')
ROUNDS = ('15-hull','group8','round4','round8')
DESIGNS = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]


def clean(j,m):
    return 'ok',(),(m&3,)


def control(r,methods=METHODS):
    for budget in CAPS:
        baseline = None
        for method in methods:
            trace = policy(method,clean,DESIGNS,6,budget-20,812+20*r,[])['trace']
            if baseline is None:
                baseline = sorted(trace)
            assert sorted(trace)==baseline and len(set((j,m) for j,m,*_ in trace))==budget-20
            switches = sum(a[0]!=b[0] for a,b in zip(trace,trace[1:]))
            yield dict(rep=r,budget=budget,method=method,switches=switches,matched=1)


def evaluate(r):
    methods = ROUNDS if r>=900 else METHODS
    return list(control(r,methods)),[row for mode in ('mixed','double','same','exact')
                                     for row in trial(r,DESIGNS,clean,[],20,methods,mode,locality=True)]


def main(path,rounds=False):
    path.mkdir(exist_ok=False)
    with ProcessPoolExecutor(2) as pool:
        results = list(pool.map(evaluate,range(900,1050) if rounds else range(750,900)))
    controls = [row for group,_ in results for row in group]
    rows = [row for _,group in results for row in group]
    assert len(controls)==2400 and len(rows)==9600
    grouped = defaultdict(list)
    for row in rows:
        grouped[row['mode'],row['budget'],row['method']].append(row['switches'])
    summary = list(summarize(rows,'15-hull'))
    for row in summary:
        m,b,k = (row[key] for key in ('mode','budget','method'))
        count = mean(grouped[m,b,k])
        reference = mean(grouped[m,b,'15-hull'])
        row.update(switches=round(count,4),saved_pct=round(100*(1-count/reference),4))
    save(path/'control.csv',controls)
    save(path/'summary.csv',summary)
    save(path/'pairs.csv',rows)


if __name__=='__main__':
    main(Path(sys.argv[1]),'--rounds' in sys.argv)
