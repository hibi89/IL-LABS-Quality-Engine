"""Exploratory cross-budget comparison of already completed, matched trials."""
from statistics import mean,stdev
from pathlib import Path
import sys

from quality_engine.contracts import require
from .confirmation_study import REPS
from .contrast import MODES
from .paired import save


def costs(rows,reps=REPS):
    arms = (('confirm',336),('7',480))
    selected = {}
    for item in rows:
        arm = item['method'],int(item['budget'])
        if arm not in arms:
            continue
        k = (item['mode'],int(item['rep']),arm)
        require(k not in selected,'duplicate cost comparison')
        require(int(item['paid'])+int(item['training'])==arm[1],'unequal charge')
        selected[k] = item
    require(len(selected)==len(MODES)*len(reps)*2,'incomplete comparison')
    for mode in (*MODES,'pairMean'):
        modes = MODES[-3:] if mode=='pairMean' else (mode,)
        a,b = [],[]
        for rep in reps:
            own,base = [],[]
            for m in modes:
                x,y = (selected[m,rep,arm] for arm in arms)
                require(x['task_id']==y['task_id'] and x['total']==y['total'],'unpaired cost')
                own.append(100*int(x['found'])/int(x['total']))
                base.append(100*int(y['found'])/int(y['total']))
            a.append(mean(own))
            b.append(mean(base))
        d = [x-y for x,y in zip(a,b,strict=True)]
        yield dict(mode=mode,n=len(reps),candidate_budget=336,reference_budget=480,
                   confirm_pct=round(mean(a),4),legacy_pct=round(mean(b),4),
                   delta=round(mean(d),4),half95=round(1.96*stdev(d)/len(d)**.5,4),
                   less=sum(x<0 for x in d),equal=sum(x==0 for x in d),more=sum(x>0 for x in d))


if __name__=='__main__':
    from .check_studies import table
    save(Path(sys.argv[2]),costs(table(Path(sys.argv[1]))))
