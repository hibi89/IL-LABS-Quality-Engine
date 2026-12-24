"""New paired seeds and four removal comparisons. No changes to QE15-012 results."""
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys

from quality_engine.confirmation import MODES as CONFIRM
from . import census_study
from .paired import save

REPS = range(6600,6900)
METHODS = (*census_study.METHODS[:10],*CONFIRM)


def evaluate(rep):
    return census_study.evaluate(rep,designs_to_test=METHODS,confirm=True)


def summary(rows,reps=REPS):
    yield from census_study.summary(rows,reps,methods=METHODS,confirm=True)


def main(folder):
    if not __debug__:
        raise RuntimeError('assertions required')
    folder.mkdir(exist_ok=False)
    path = folder/'pairs.csv'
    with path.open('x',encoding='utf8',newline='') as f, ProcessPoolExecutor(4) as pool:
        for j,group in enumerate(pool.map(evaluate,REPS),1):
            if j==1:
                writer = csv.DictWriter(f,fieldnames=list(group[0]),lineterminator='\n')
                writer.writeheader()
            writer.writerows(group)
            if j%10==0:
                f.flush()
                print(j,j*len(group),flush=True)
    with path.open(encoding='utf8',newline='') as f:
        save(folder/'summary.csv',summary(csv.DictReader(f)))


if __name__=='__main__':
    main(Path(sys.argv[1]))
