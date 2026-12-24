"""Synthetic fixed-budget comparisons. Each condition starts with a fresh planner."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

from quality_engine.exact_cost import exact_cost
from .paired import trial,summarize,save,CAPS


def evaluate(r):
    designs = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]
    def base(j,m):
        return 'ok',(),(m&3,)
    return [row for mode in ('exact','mixed','double','same')
            for row in trial(r,designs,base,[],20,('7','15-hull','15-serial'),mode,
                             CAPS+(800,980) if mode=='exact' else CAPS)]


def theory():
    for d in (6,10):
        for budget in CAPS+(800,980):
            item = exact_cost(20,1<<d,budget-20)
            yield dict(axes=d,total=budget,mean_pct=round(100*float(item['recall']),5),
                       chance_pct=round(100*float(item['chance']),5),
                       mean95=item['mean95']+20,chance95=item['chance95']+20)


def main(folder):
    folder.mkdir(exist_ok=False)
    save(folder/'theory.csv',theory())
    with ProcessPoolExecutor(2) as pool:
        rows = [row for batch in pool.map(evaluate,range(600,750)) for row in batch]
    assert len(rows)==8100
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summarize(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
