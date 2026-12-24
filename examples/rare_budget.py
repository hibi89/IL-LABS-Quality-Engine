"""Independent repetitions of the exact-condition and multiplicity stress tests."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

from .paired import save,summarize,trial

METHODS = ('random','7','15-hull','15-defer')
EXACT = (180,340,480,660,800,980,1300)


def bound(blocks, axes, queries):
    """Expected recall ceiling for independent one-point faults and no other signal."""
    if not all(type(v) is int and v>0 for v in (blocks,axes)) or (
            type(queries) is not int or queries<0 or axes>64):
        raise ValueError('invalid exact experiment')
    return min(1,2*queries/(blocks*((1<<axes)+1)))


def evaluate(rep):
    designs = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]
    def base(j,m):
        return 'ok',(),(m&3,)
    return [row for mode in ('exact','same','double')
            for row in trial(rep,designs,base,[],20,METHODS,mode,
                             EXACT if mode=='exact' else (480,660))]


def main(folder):
    folder.mkdir(exist_ok=False)
    with ProcessPoolExecutor(2) as pool:
        rows = [x for group in pool.map(evaluate,range(450,600)) for x in group]
    assert len(rows)==150*len(METHODS)*(len(EXACT)+4)
    assert all(x['found']==20 for x in rows if x['budget']==1300)
    save(folder/'pairs.csv',rows)
    summary = list(summarize(rows))
    save(folder/'summary.csv',summary)
    for row in summary:
        print(*(row[k] for k in ('mode','budget','method','pct','delta','half95','reached95')))


if __name__=='__main__':
    main(Path(sys.argv[1]))
