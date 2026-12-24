"""Independent scenario labels. All features are computed before scoring."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from math import sqrt
from pathlib import Path
from statistics import mean, stdev
import sys

from .paired import save
from .silent import Meter, scenario
from quality_engine.campaign import _execute, plan
from quality_engine.calibration import fit,evaluate,metrics
from quality_engine.contracts import pretty

KINDS = ('point','interaction','step','clean','waiver','interval')


def experiment(r):
    rows = []
    for kind in KINDS:
        # Outputs for legitimate exceptions and faults can be identical.
        req,a,_ = scenario(2041+r,kind,1)
        if kind=='waiver':
            a = replace(a,run=lambda i,x:dict(z=2*x['a']+int(x['a']==18)))
        if kind=='interval':
            a = replace(a,run=lambda i,x:dict(z=2*x['a']+100*int(x['a']>=18)))
        a = replace(a,oracle=None,oracle_version='none',cross_check=True)
        meter = Meter()
        spec,designs = plan(req,a)
        result = _execute(a,spec,designs,meter)
        study = result['intervention']
        output, = study['panels'][0]['outputs']
        old = any(t['counterexamples'] for t in output['challenge'])
        cross = output['corroboration']
        new = cross['status']=='CANDIDATE'
        assert new==bool(study['flagged_inputs'])
        paid = meter.index-meter.phases['reproduction']
        assert paid<=47
        rows.append(dict(id=f'{kind}-{r}',kind=kind,rep=r,original=int(old),priority=int(new),
                         held=int(cross['status']=='HOLD'),score=cross['score'],
                         paid=paid,reproduction=meter.phases['reproduction']))
    return rows


def labeled(rows):
    # Presence of the planted mechanism, even when the enabling input wasn't reached.
    return [dict(id=r['id'],score=r['score'],label=r['kind'] in ('point','interaction','interval'))
            for r in rows]


def analyze(training,rows):
    model = fit(labeled(training),bins=3,minimum=20)
    items = labeled(rows)
    calibrated = evaluate(model,items)
    labels = [x['label'] for x in items]
    old = metrics(labels,[dict(decision=bool(x['original']),probability=x['original']) for x in rows])
    new = metrics(labels,[dict(decision=None if x['held'] else bool(x['priority']),
                               probability=x['score']) for x in rows])
    return dict(binary=old,priority=new,calibrated=calibrated['metrics'],
                train_id=model['training'],test_id=calibrated['test'],
                calibration_counts=model['counts'],drift=calibrated['drift'])


def summary(rows):
    for key in KINDS:
        group = [r for r in rows if r['kind']==key]
        assert [x['rep'] for x in group]==list(range(150,300))
        diff = [(x['priority']-x['original'])*100 for x in group]
        yield dict(kind=key,n=len(group),old=sum(x['original'] for x in group),
                   new=sum(x['priority'] for x in group),held=sum(x['held'] for x in group),
                   delta=round(mean(diff),4),half95=round(1.96*stdev(diff)/sqrt(len(group)),4),
                   paid=round(mean(x['paid'] for x in group),4),
                   reproduction=round(mean(x['reproduction'] for x in group),4))


def main(path):
    path.mkdir(exist_ok=False)
    with ProcessPoolExecutor(2) as pool:
        training = [x for part in pool.map(experiment,range(1000,1150)) for x in part]
        test = [x for part in pool.map(experiment,range(150,300)) for x in part]
    save(path/'pairs.csv',test)
    save(path/'summary.csv',summary(test))
    result = analyze(training,test)
    (path/'calibration.json').write_text(pretty(result),encoding='utf8')


if __name__=='__main__':
    main(Path(sys.argv[1]))
