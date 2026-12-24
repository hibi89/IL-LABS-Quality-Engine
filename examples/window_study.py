"""Earlier, recent, control and unseen periods. All labels are synthetic."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from statistics import mean,stdev
from time import perf_counter_ns,process_time_ns
import sys

from quality_engine.calibration import fit,metrics
from quality_engine.contracts import digest,require
from quality_engine.drift import Panel,apply,refresh
from quality_engine.risk import decided_gate,triage
from .paired import save
from .time_exchange import peak_bytes

REPS = range(5100,5250)
MODES = ('stable','ties','missing','low','inverted','tails','local','scarce','late')
ARMS = ('fixed','cutoff','recent','local5','local4')
METHODS = ARMS+('wilson',)


def panel(rep,epoch,setting):
    require(setting in MODES and 0<=epoch<5,'invalid population')
    rng = Random(rep+100000*epoch)
    rows = []
    for i in range(1200 if epoch==4 else 2400):
        x,u = rng.random(),rng.random()
        mode = setting if epoch>=2 else 'stable'
        if mode=='low':
            x *= .1
        p = abs(2*x-1)**3 if mode=='tails' else x**6 if mode=='scarce' else x**3
        y = u<p
        if mode=='inverted' or (mode=='local' and .78<=x<.94) or (mode=='late' and epoch==4):
            y = not y
        score = round(x,1) if mode=='ties' else x
        if i%31==0 or (mode=='missing' and i%2==0):
            score = None
        rows.append(dict(id=f'w{rep}.{epoch}.{i}',score=score,label=y))
    return Panel(epoch,rows)


def prepare(method,panels):
    previous,old_control,recent,controls = panels
    if method in ('fixed','cutoff'):
        model = fit(previous.rows,bins=12,minimum=30)
        gate = decided_gate(model,(old_control if method=='fixed' else controls).rows)
        return model,gate,None
    return refresh(previous,recent,controls,as_of=4,max_age=2,
                   ordering='score' if method=='recent' else 'local',
                   percent=4 if method=='local4' else 5)


def timed(fn):
    wall,cpu = perf_counter_ns(),process_time_ns()
    result = fn()
    return result,perf_counter_ns()-wall,process_time_ns()-cpu


def tally(truth,predictions):
    stats = metrics(truth,predictions)
    n = stats['fp']+stats['tn']+stats['held_negative']
    stats['overall_fpr'] = stats['fp']/n if n else None
    return stats


def evaluate(rep):
    output = []
    early = [panel(rep,t,'stable') for t in range(2)]
    for group,mode in enumerate(MODES):
        panels = early+[panel(rep,t,mode) for t in (2,3)]
        # Only observed input IDs and scores cross the prediction boundary.
        test = panel(rep,4,mode).rows
        values = [dict(id=r['id'],score=r['score']) for r in test]
        cohort = digest(values)
        missing = sum(r['score'] is None for r in values)
        order = (rep+group)%len(ARMS)
        raw_id = None
        forecasts = {}
        for method in ARMS[order:]+ARMS[:order]:
            (model,gate,history),prep,train_cpu = timed(lambda:prepare(method,panels))
            result,wall,cpu = timed(lambda:triage(model,gate,values) if history is None else
                                   apply(model,gate,history,values,at=4))
            raw = result['unrestricted']
            if history:
                key = digest(raw)
                require(raw_id is None or raw_id==key,'recent predictions differ')
                raw_id = key
            context = dict(rep=rep,mode=mode,sample=cohort,training=model['training'],
                           controls=gate.source,missing=missing,cutoff=gate.cutoff,
                           drift=result['drift'],history_shift=history.prior_shift if history else None,
                           changed=len(history.changed) if history else None,
                           coverage=history.compared if history else None,
                           negatives=gate.negatives,decided_controls=gate.decided_controls,
                           control_flags=gate.control_flags,setup_ns=prep,setup_cpu=train_cpu,
                           apply_ns=wall,apply_cpu=cpu,peak=peak_bytes())
            forecasts[method]=(context,result['guarded'])
            if method=='recent':
                baseline = dict(context,controls=None,cutoff=None,negatives=None,
                                decided_controls=None,control_flags=None,
                                setup_ns=None,setup_cpu=None,apply_ns=None,apply_cpu=None,peak=None)
                forecasts['wilson']=(baseline,raw)
        truth = [r['label'] for r in test]
        for method in METHODS:
            context,answers = forecasts[method]
            output.append(dict(method=method,**context,**tally(truth,answers)))
    return output


def summary(rows):
    rows = list(rows)
    index = {(int(r['rep']),r['mode'],r['method']):r for r in rows}
    require(len(index)==len(rows)==len(REPS)*len(MODES)*len(METHODS),'incomplete paired study')

    def value(row,k):
        return None if row[k] in (None,'') else float(row[k])

    def delta(current,other,key):
        pairs = [(value(a,key),value(b,key)) for a,b in zip(current,other,strict=True)]
        diffs = [a-b for a,b in pairs if a is not None and b is not None]
        return (len(diffs),round(mean(diffs),7) if diffs else None,
                round(1.96*stdev(diffs)/len(diffs)**.5,7) if len(diffs)>1 else None)

    for mode in MODES:
        fixed = [index[i,mode,'fixed'] for i in REPS]
        recent = [index[i,mode,'recent'] for i in REPS]
        for method in METHODS:
            group = [index[i,mode,method] for i in REPS]
            for i,r,a,b in zip(REPS,group,fixed,recent,strict=True):
                require(a['sample']==r['sample'] and a['missing']==r['missing'],'unequal evaluation')
                reference = a if method in ('fixed','cutoff') else b
                require(r['training']==reference['training'] and r['drift']==reference['drift'],
                        'incorrect learner')
                if method not in ('fixed','wilson'):
                    require(r['controls']==b['controls'],'changed independent controls')
                if mode=='late':
                    same = index[i,'stable',method]
                    require(r['sample']==same['sample'] and r['training']==same['training'] and
                            r['controls']==same['controls'] and r['cutoff']==same['cutoff'] and
                            int(r['fp'])==int(same['tp']) and int(r['fn'])==int(same['tn']),
                            'future labels changed decisions')
                tp,tn,fp,fn,hp,hn = [int(r[k]) for k in
                                     ('tp','tn','fp','fn','held_positive','held_negative')]
                require(tp+tn+fp+fn+hp+hn==int(r['total'])==1200 and
                        min(tp,tn,fp,fn,hp,hn)>=0 and hp+hn>=int(r['missing']),
                        'bad population counts')
                for key,u,v in [('fpr',fp,fp+tn),('overall_fpr',fp,fp+tn+hn),
                                ('precision',tp,tp+fp),('recall',tp,tp+fn),
                                ('overall_recall',tp,tp+fn+hp),('fnr',fn,fn+tp),('hold',hp+hn,1200)]:
                    require(value(r,key)==(u/v if v else None),'bad denominator '+key)
            for key in ('fpr','overall_fpr','precision','recall','overall_recall','fnr','hold',
                        'held_positive','held_negative','missing','ece','brier','drift','history_shift',
                        'changed','coverage','cutoff','negatives','decided_controls','control_flags',
                        'setup_ns','setup_cpu','apply_ns','apply_cpu','peak'):
                obs = [value(r,key) for r in group if value(r,key) is not None]
                n,d,h = delta(group,fixed,key)
                m,g,k = delta(group,recent,key)
                yield dict(mode=mode,method=method,metric=key,n=len(obs),
                           avg=round(mean(obs),7) if obs else None,paired_fixed=n,vs_fixed=d,
                           half95_fixed=h,paired_recent=m,vs_recent=g,half95_recent=k,
                           above5=sum(v>.05 for v in obs) if obs and key in ('fpr','overall_fpr') else None)


def main(folder):
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(3) as pool:
        for i,group in enumerate(pool.map(evaluate,REPS),1):
            rows.extend(group)
            if i%10==0:
                print(i,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
