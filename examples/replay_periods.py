"""Replay frozen period studies and reconcile all non-timing fields with original deposits."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

from quality_engine.contracts import digest,require
from .check_studies import ROOT,table
from . import period_study,local_study
from .paired import save

STUDIES = {'QE17-009':period_study,'QE17-010':local_study}
TIMING = {'setup_ns','setup_cpu','select_ns','select_cpu','apply_ns','apply_cpu','peak'}


def fixed(r):
    return {k:('' if v is None else str(v)) for k,v in r.items() if k not in TIMING}


def key(r):
    return int(r['rep']),r['mode'],r['method']


def compare(folder=ROOT/'QE17-011'):
    for ref,study in STUDIES.items():
        original = {key(r):fixed(r) for r in table(ROOT/ref/'pairs.csv.gz')}
        replayed = list(table(folder/(ref+'.csv.gz')))
        require(len(replayed)==len(original)==len({key(r) for r in replayed}),'invalid cohort')
        list(study.summary(replayed))
        for mode in study.MODES:
            for method in study.METHODS:
                fields = set()
                rows = []
                old,new = [],[]
                for r in replayed:
                    if r['mode']!=mode or r['method']!=method:
                        continue
                    before,after = original[key(r)],fixed(r)
                    require(before.keys()==after.keys() and
                            all(before[k]==after[k] for k in
                                ('sample','probe','missing','labels','probe_used','limit','total')),
                            'different replay inputs or costs')
                    delta = sorted(k for k in before if before[k]!=after[k])
                    fields.update(delta)
                    rows.append(delta)
                    old.append(before)
                    new.append(after)
                require(len(rows)==len(study.REPS),'missing repetition')
                yield dict(study=ref,mode=mode,method=method,n=len(rows),changed=sum(map(bool,rows)),
                           different_predictions=sum('prediction' in d for d in rows),
                           different_decisions=sum(any(k in d for k in ('tp','tn','fp','fn',
                               'held_positive','held_negative')) for d in rows),
                           fields=' '.join(sorted(fields)),baseline=digest(old),current=digest(new))


def main(folder,workers=3):
    from gzip import compress,decompress
    folder.mkdir(exist_ok=False)
    with ProcessPoolExecutor(workers) as pool:
        for ref,study in STUDIES.items():
            rows = []
            for j,group in enumerate(pool.map(study.evaluate,study.REPS),1):
                rows.extend(group)
                if j%10==0:
                    print(ref,j,len(rows),flush=True)
            path = folder/(ref+'.csv')
            save(path,rows)
            data = path.read_bytes()
            packed = compress(data,compresslevel=9,mtime=0)
            require(decompress(packed)==data,'failed compression')
            (folder/(ref+'.csv.gz')).write_bytes(packed)
    save(folder/'replay.csv',compare(folder))


if __name__=='__main__':
    main(Path(sys.argv[1]))
