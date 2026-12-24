"""Run reproducible offline paired sweeps. Each requested cap starts from scratch."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .paired import CORE, ABLATE, synthetic, save, summarize

HIGH = ('random','pairwise','rotation','unrotated','halton','orthogonal',
        'subspace','sensitive','no-focus','rare','projection','15','15-rare','15-sensitive')


def batch(r):
    return (synthetic(r,6,'mixed',CORE+ABLATE) +
            synthetic(r,6,'double',('7','11','projection','15','15-rare','15-sensitive')) +
            synthetic(r,6,'exact',('random','7','11','projection','15','15-rare')) +
            synthetic(r,10,'mixed',HIGH) + synthetic(r,10,'exact',HIGH))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--workers',type=int,choices=range(1,5),default=2)
    opts = parser.parse_args()
    opts.out.mkdir(parents=True,exist_ok=False)
    with ProcessPoolExecutor(opts.workers) as pool:
        data = []
        for r,chunk in enumerate(pool.map(batch,range(150))):
            save(opts.out/f'run{r:03}.csv',chunk)
            data.extend(chunk)
            if r%10==9:
                print(r+1,flush=True)
    for d,ref in [(6,'7'),(10,'random')]:
        save(opts.out/f'summary{d}.csv',summarize([x for x in data if x['d']==d],ref))


if __name__=='__main__':
    main()
