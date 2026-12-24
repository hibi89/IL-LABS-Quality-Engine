"""QE15-002 independent budgets and two seeded cohorts."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

from .paired import trial, save, summarize


def run(r):
    methods = ('7','15','15-diverse') if r<300 else ('7','15-diverse','15-hull')
    designs = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]
    def base(j,m):
        return 'ok',(),(m&3,)
    return [x for mode in ('mixed','double','same','exact')
            for x in trial(r,designs,base,[],20,methods,mode,(180,336,340,480,660))]


if __name__=='__main__':
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=False,parents=True)
    with ProcessPoolExecutor(2) as pool:
        for first in ((300,) if '--hull' in sys.argv else (0,150)):
            rows = [x for result in pool.map(run,range(first,first+150)) for x in result]
            save(folder/f'pairs{first}.csv',rows)
            save(folder/f'cohort{first}.csv',summarize(rows))
