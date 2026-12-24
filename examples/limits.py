"""Predeclared repeat-evidence and bounded-cost contrasts. Same paired evaluator."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

from . import contrast
from .paired import save


REPS = range(3050,3200)
METHODS = ('7','15-hull','nearD','opposite','combined','witness','bounded')


def evaluate(rep):
    return contrast.evaluate(rep, METHODS)


def summary(rows):
    for row in rows:
        if (row['method']=='bounded' and int(row['weighted'])>int(row['d'])*20
                or row['method']=='witness' and row['mode'] in ('exact','sparseExact')
                and int(row['weighted'])):
            raise ValueError('invalid reallocation')
    yield from contrast.summary(rows, REPS, METHODS)


def main(folder):
    if not __debug__:
        raise RuntimeError('assertions required')
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(2) as executor:
        for rep,group in zip(REPS,executor.map(evaluate, REPS),strict=True):
            rows.extend(group)
            if (rep+1)%10==0:
                print(rep,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
