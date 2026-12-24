"""Fixed-sequence negative-control comparison. Test labels stay outside triage."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, stdev
import sys
from time import perf_counter, process_time

from quality_engine.calibration import fit, metrics
from quality_engine.contracts import digest
from quality_engine.risk import calibrate_gate, decided_gate, triage
from .paired import save
from .rank_gate import MODES, sample
from .time_exchange import peak_bytes

REPS = range(2900,3050)
METHODS = ('wilson','rank','binomial','decided5','decided4')


def timed(fn):
    t,c = perf_counter(),process_time()
    result = fn()
    return result,round((perf_counter()-t)*1000,4),round((process_time()-c)*1000,4)


def evaluate(rep):
    rows = []
    for setting in ('normal','ties'):
        training = sample(7911+rep,2400,setting)
        controls = sample(17911+rep,2400,setting)
        model,fit_ms,fit_cpu = timed(lambda: fit(training,bins=12,minimum=30))
        available = METHODS[1:]
        i = rep % len(available)
        plans = {}
        for key in available[i:]+available[:i]:
            plans[key] = timed(lambda: (
                decided_gate(model,controls,percent=int(key[-1])) if key.startswith('decided')
                else calibrate_gate(model,controls,conditional=key=='binomial')))
        peak_fit = peak_bytes()
        for mode in MODES:
            if (mode=='ties')!=(setting=='ties'):
                continue
            test = sample(27911+rep,1200,mode)
            masked = [dict(id=x['id'],score=x['score']) for x in test]
            sample_id = digest(masked)
            labels = [x['label'] for x in test]
            baseline = None
            for key,(gate,ms,cpu) in plans.items():
                obs,wall,elapsed = timed(lambda: triage(model,gate,masked))
                if baseline is None:
                    baseline = obs['unrestricted']
                assert baseline==obs['unrestricted']
                assert all(new==old or new['decision'] is None and old['decision'] is True
                           for new,old in zip(obs['guarded'],baseline,strict=True))
                # Wilson metrics reuse that exact prediction vector. No separate timing.
                for name,values in ([(key,obs['guarded'])]+([('wilson',baseline)] if key=='rank' else [])):
                    stats = metrics(labels,values)
                    negative = stats['fp']+stats['tn']+stats['held_negative']
                    raw = name=='wilson'
                    rows.append(dict(rep=rep,mode=mode,method=name,model=gate.learner,
                                     control=gate.source,sample=sample_id,
                                     drift=obs['drift'],cutoff=None if raw else gate.cutoff,
                                     control_decisions=gate.decided_controls if gate.decided_percent else None,
                                     control_flags=gate.control_flags if gate.decided_percent else None,
                                     checks=gate.checks if gate.decided_percent else None,
                                     overall_fpr=stats['fp']/negative if negative else None,**stats,
                                     fit_ms=fit_ms,fit_cpu=fit_cpu,peak_fit=peak_fit,
                                     gate_ms=None if raw else ms,gate_cpu=None if raw else cpu,
                                     triage_ms=None if raw else wall,triage_cpu=None if raw else elapsed,
                                     peak_test=peak_bytes()))
    return rows


def summary(rows):
    index = {(int(x['rep']),x['mode'],x['method']):x for x in rows}
    if len(rows)!=len(index) or len(index)!=len(REPS)*len(MODES)*len(METHODS):
        raise ValueError('wrong population')
    def values(records,key):
        return [float(x[key]) if x[key] not in (None,'') else None for x in records]
    for mode in MODES:
        ref = [index[r,mode,'binomial'] for r in REPS]
        for key in METHODS:
            records = [index[r,mode,key] for r in REPS]
            for a,b in zip(ref,records,strict=True):
                if any(a[k]!=b[k] for k in ('model','control','sample','drift','brier','ece','tn','fn')):
                    raise ValueError('different observation or score')
                tp,tn,fp,fn,hp,hn = [int(b[k]) for k in ('tp','tn','fp','fn','held_positive','held_negative')]
                if tp+tn+fp+fn+hp+hn!=1200 or min(tp,tn,fp,fn,hp,hn)<0:
                    raise ValueError('invalid confusion matrix')
                for name,count,total in (
                    ('precision',tp,tp+fp),('recall',tp,tp+fn),('fpr',fp,fp+tn),
                    ('fnr',fn,tp+fn),('hold',hp+hn,1200),('overall_fpr',fp,fp+tn+hn),
                    ('overall_recall',tp,tp+fn+hp)):
                    if (count/total if total else None)!=values([b],name)[0]:
                        raise ValueError('bad denominator '+name)
                if mode=='shift' and hp+hn!=1200:
                    raise ValueError('unrecognized shift')
            for metric in ('fpr','overall_fpr','precision','recall','overall_recall','fnr',
                           'hold','ece','brier','cutoff','control_decisions','control_flags','checks',
                           'fit_ms','fit_cpu','gate_ms','gate_cpu','triage_ms','triage_cpu','peak_fit','peak_test'):
                full = values(records,metric)
                available = [x for x in full if x is not None]
                paired = [x-y for x,y in zip(full,values(ref,metric),strict=True)
                          if x is not None and y is not None]
                yield dict(mode=mode,method=key,metric=metric,n=len(available),pairs=len(paired),
                           avg=round(mean(available),7) if available else None,
                           delta=round(mean(paired),7) if paired else None,
                           half95=round(1.96*stdev(paired)/len(paired)**.5,7) if len(paired)>1 else None,
                           above5=sum(x>.05 for x in available) if available and metric in ('fpr','overall_fpr') else None)


def main(folder):
    if not __debug__:
        raise RuntimeError('assertions required')
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(2) as pool:
        for i,group in enumerate(pool.map(evaluate,REPS),1):
            rows.extend(group)
            if i%10==0:
                print(i,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
