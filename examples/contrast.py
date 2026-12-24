"""Is another failure close to a first hit, far away or neither? Evaluator only."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, stdev
import sys

from .paired import save, summarize, trial
from .time_exchange import peak_bytes


REPS = range(2600, 2750)
MODES = ('mixed','same','exact','sparseExact','sparsePair','sparseNear','sparseRandom')
METHODS = ('7','15-hull','nearD','close','unrelated','opposite','revisit','combined')
BUDGETS = (180,336,340,480,660)


def evaluate(rep, methods_to_test=METHODS):
    designs = [dict(changes=dict.fromkeys(range(6), True)) for _ in range(20)]
    def base(j,m):
        return 'ok', (), (m & 3,)
    result = []
    for i, mode in enumerate(MODES):
        shift = (rep+i) % len(methods_to_test)
        methods = methods_to_test[shift:]+methods_to_test[:shift]
        for row in trial(rep, designs, base, [], 20, methods, mode, BUDGETS,
                         locality=True, neighborhood=True, contrasts=True):
            result.append(dict(row, worker_peak=peak_bytes()))
    return result


def summary(rows, reps=REPS, methods_to_test=METHODS):
    order = {k:i for i,k in enumerate(methods_to_test)}
    lookup = {}
    for row in rows:
        mode, key, rep, d, b = (row['mode'], row['method'], int(row['rep']),
                                 int(row['d']), int(row['budget']))
        if (mode not in MODES or rep not in reps or b not in BUDGETS
                or key not in order or d!=6 or (mode,b,key,rep) in lookup):
            raise ValueError('bad replicate')
        lookup[mode,b,key,rep] = row
        n = {'same':40,'sparseExact':4,'sparseNear':8,'sparsePair':8,'sparseRandom':8}.get(mode,20)
        if int(row['total'])!=n or int(row['feasible'])!=n or not 0<=int(row['found'])<=n:
            raise ValueError('denominator differs')
        paid = int(row['contrast_calls'])
        if not 0<=paid<=20 or paid+int(row['contrast_reused'])+int(row['contrast_pending'])>20:
            raise ValueError('bad contrast count')
        if key in ('nearD','15-hull','7','revisit') and paid:
            raise ValueError('unexpected contrast')
        for k in ('first','at80','at95'):
            if row[k] not in (None, '') and not 20<int(row[k])<=b:
                raise ValueError('wrong call position')
        if bool(row['at95'])!=(100*int(row['found'])>=95*n):
            raise ValueError('threshold contradiction')
    def rate(mode,b,key,r):
        x = lookup[mode,b,key,r]
        return 100*int(x['found'])/int(x['total'])
    for mode in MODES:
        for b in BUDGETS:
            control = [lookup[mode,b,key,r] for key in methods_to_test for r in reps]
            for x in summarize(control):
                key = x['method']
                own = [lookup[mode,b,key,r] for r in reps]
                option = {}
                for ref,col in (('nearD','near'),('15-hull','hull')):
                    diff = [rate(mode,b,key,r)-rate(mode,b,ref,r) for r in reps]
                    option[col+'_delta'] = round(mean(diff),4)
                    option[col+'_half95'] = round(1.96*stdev(diff)/len(diff)**.5,4)
                for col in ('switches','probes','contrast_calls','contrast_reused',
                            'contrast_pending','weighted','windows'):
                    option[col] = round(mean(int(z[col]) for z in own),4)
                yield dict(x,**option,worker_peak_max=max(int(z['worker_peak']) for z in own))
    for b in BUDGETS:
        for key in methods_to_test:
            diffs = [mean(rate(m,b,key,r)-rate(m,b,'nearD',r) for m in MODES[-3:])
                     for r in reps]
            yield dict.fromkeys([*x,*option,'worker_peak_max']) | dict(
                mode='pairMean', d=6, method=key, budget=b, n=len(reps),
                near_delta=round(mean(diffs),4), near_half95=round(1.96*stdev(diffs)/len(diffs)**.5,4))


def main(folder):
    if not __debug__:
        raise RuntimeError('assertions required')
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(2) as executor:
        for rep,group in zip(REPS, executor.map(evaluate,REPS),strict=True):
            rows.extend(group)
            if (rep+1)%10==0:
                print(rep,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
