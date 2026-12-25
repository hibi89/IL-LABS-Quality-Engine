"""Check that adding projection tables did not change the older admission policies."""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import sys

from quality_engine.admission import Admission
from quality_engine.contracts import digest, require
from quality_engine.transfer import STRATEGIES
from .admission_study import FAMILIES, REPS, evaluate, population
from .check_studies import ROOT, table
from .paired import save


def rerun(family,rep):
    designs = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]
    profiles = [[dict(shape=[1,0,0,0,0],history=dict(version=1,dimension=6,
                 stats={k:[100,70 if k=='holes' else 40] for k in STRATEGIES}))]]
    return evaluate(rep,designs,population(family,rep),profiles,methods=Admission.legacy)


def fingerprint(r):
    return {k:'' if v is None else str(v) for k,v in r.items() if k not in ('wall_ns','cpu_ns','peak')}


def compare(family,workers):
    directory = ROOT/'QE15-015'/family
    def key(r):
        return int(r['rep']),r['scope'],r['mode'],int(r['budget']),r['method']
    prior = {key(r):fingerprint(r) for r in table(directory/'pairs.csv.gz')
             if r['method'] in Admission.legacy}
    require(len(prior)==24000,'missing deposited cohort')
    with ProcessPoolExecutor(workers) as pool:
        for i,group in enumerate(pool.map(partial(rerun,family),REPS),1):
            for r in group:
                k = key(r)
                require(prior.pop(k)==fingerprint(r),'legacy ranking changed')
            if i%10==0:
                print(family,i,flush=True)
            yield dict(family=family,rep=REPS[i-1],rows=len(group),
                       verified=digest(sorted((key(r),fingerprint(r)) for r in group)))
    require(not prior,'incomplete replay')


def reference():
    """Recompute each verified fingerprint from the original frozen measurements."""
    for family in FAMILIES:
        groups = {i:[] for i in REPS}
        for r in table(ROOT/'QE15-015'/family/'pairs.csv.gz'):
            if r['method'] in Admission.legacy:
                rep = int(r['rep'])
                k = (rep,r['scope'],r['mode'],int(r['budget']),r['method'])
                groups[rep].append((k,fingerprint(r)))
        for rep,group in groups.items():
            require(len(group)==len({k for k,r in group})==160,'incomplete original rankings')
            yield dict(family=family,rep=rep,rows=len(group),verified=digest(sorted(group)))


def main(path,workers=2):
    rows = [record for family in FAMILIES for record in compare(family,workers)]
    save(path,rows)


if __name__=='__main__':
    main(Path(sys.argv[1]))
