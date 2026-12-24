"""150 independent noisy-sensor populations. Evaluation labels stay downstream."""
from concurrent.futures import ProcessPoolExecutor
from math import sqrt
from pathlib import Path
from statistics import mean,stdev
import sys

from quality_engine.calibration import fit,metrics
from quality_engine.risk import calibrate_gate,triage
from .reliability import population
from .paired import save

MODES = ('normal','ties','invert','missing','shift')


def sample(seed,n,mode):
    rows = population(seed,n,mode)
    for i,row in enumerate(rows):
        if mode=='ties' and row['score'] is not None:
            row['score'] = round(row['score'],1)
        if mode=='missing' and i%2==0:
            row['score'] = None
    return rows


def compare(r):
    results = []
    for setting in ('normal','ties'):
        model = fit(sample(7911+r,2400,setting),bins=12,minimum=30)
        controls = sample(17911+r,2400,setting)
        gates = [calibrate_gate(model,controls,conditional=x) for x in (False,True)]
        for mode in MODES:
            if (mode=='ties')!=(setting=='ties'):
                continue
            test = sample(27911+r,1200,mode)
            masked = [dict(id=x['id'],score=x['score']) for x in test]
            a,b = [triage(model,gate,masked) for gate in gates]
            for method,values in [('wilson',a['unrestricted']),('rank',a['guarded']),
                                  ('binomial',b['guarded'])]:
                measure = metrics([x['label'] for x in test],values)
                negative = measure['fp']+measure['tn']+measure['held_negative']
                results.append(dict(rep=r,mode=mode,method=method,
                    overall_fpr=measure['fp']/negative if negative else None,
                    drift=a['drift'],**measure))
    return results


def summary(rows):
    for mode in MODES:
        old = [x for x in rows if x['mode']==mode and x['method']=='wilson']
        for method in ('wilson','rank','binomial'):
            samples = [x for x in rows if x['mode']==mode and x['method']==method]
            assert [x['rep'] for x in samples]==list(range(150))
            for metric in ('fpr','overall_fpr','overall_recall','recall','precision','hold','fnr',
                           'ece','brier'):
                values = [x[metric] for x in samples if x[metric] is not None]
                diffs = [x[metric]-y[metric] for x,y in zip(samples,old)
                         if x[metric] is not None and y[metric] is not None]
                yield dict(mode=mode,method=method,metric=metric,n=len(values),pairs=len(diffs),
                           avg=round(mean(values),6) if values else None,
                           delta=round(mean(diffs),6) if diffs else None,
                           half95=round(1.96*stdev(diffs)/sqrt(len(diffs)),6) if len(diffs)>1 else None,
                           above5=sum(v>.05 for v in values) if metric in ('fpr','overall_fpr') else None)


def main(folder):
    folder.mkdir(exist_ok=False)
    with ProcessPoolExecutor(2) as pool:
        rows = [x for part in pool.map(compare,range(150)) for x in part]
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
