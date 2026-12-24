"""Repeated, previously seen and novel populations with a disjoint labeled probe."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from statistics import mean,stdev
import sys

from quality_engine.contracts import digest,require
from quality_engine.drift import Panel
from quality_engine.recurrence import apply,choose,prepare
from quality_engine.risk import triage
from .paired import save
from .time_exchange import peak_bytes
from .window_study import MODES,tally,timed

REPS = range(7300,7450)
PROBES = {'score':240,'loss':240,'checked':240,'short':60,'long':1200}
METHODS = ('recent5','recent4',*PROBES)
METRICS = ('fpr','overall_fpr','precision','recall','overall_recall','fnr','hold',
           'held_positive','held_negative','brier','ece','missing','drift','common','changed',
           'switched','contradiction','probe_negatives','probe_flags','labels',
           'setup_ns','setup_cpu','select_ns','select_cpu','apply_ns','apply_cpu','peak')


def draw(rep,t,setting):
    require(0<=t<=5 and setting in MODES,'unsupported population')
    rng = Random(910000+rep+t*100000)
    mode = ('inverted' if t<=1 else 'stable') if t<=3 else setting
    rows = []
    for i in range(2400 if t<4 else 1200):
        x,u = rng.random(),rng.random()
        if mode=='low':
            x *= .1
        p = abs(2*x-1)**3 if mode=='tails' else x**6 if mode=='scarce' else x**3
        y = u<p
        if mode=='inverted' or (mode=='local' and .78<=x<.94) or (mode=='late' and t==5):
            y = not y
        score = round(x,1) if mode=='ties' else x
        if i%31==0 or (mode=='missing' and i%2==0):
            score = None
        rows.append(dict(id=f'period{t}.{rep}.{i}',score=score,label=y))
    return Panel(t,rows)


def evaluate(rep):
    old,previous,latest,control = (draw(rep,t,'stable') for t in range(4))
    pairs = [(old,previous),(latest,control)]
    stages = [lambda:prepare(pairs[-1:],percent=5),lambda:prepare(pairs[-1:]),
              lambda:prepare(pairs)]
    fitted = {}
    for k in range(3):
        i = (k+rep)%3
        fitted[i] = timed(stages[i])
    results = []
    for j,mode in enumerate(MODES):
        verified = draw(rep,4,mode)
        test = draw(rep,5,mode).rows
        items = [dict(id=v['id'],score=v['score']) for v in test]
        sample = digest(items)
        missing = sum(v['score'] is None for v in items)
        rotation = (rep+j)%len(METHODS)
        answers = {}
        for method in METHODS[rotation:]+METHODS[:rotation]:
            n = PROBES.get(method,0)
            bank,setup,cpu = fitted[2 if n else int(method=='recent4')]
            if n:
                rule = method if method in ('score','loss') else 'checked'
                probe = Panel(4,verified.rows[:n])
                chosen,elapsed,used = timed(lambda:choose(bank,probe,as_of=5,max_age=6,rule=rule))
                model,gate,evidence = chosen
                forecast,wall,spent = timed(lambda:apply(*chosen,items,at=5))
                selected = evidence.selected
                details = dict(common=evidence.common,changed=len(evidence.changed),
                               probe_flags=evidence.flags,probe_negatives=evidence.negatives,
                               probe=evidence.probe,reason=evidence.reason,
                               contradiction=int(evidence.reason=='contradictory_probe'))
            else:
                model,gate = bank[0].model,bank[0].gate
                require(gate.cutoff is not None,'inadequate historical negative controls')
                forecast,wall,spent = timed(lambda:triage(model,gate,items))
                elapsed,used,selected = 0,0,1
                details = dict.fromkeys(('common','changed','probe_flags','probe_negatives','probe',
                                         'reason','contradiction'))
            costs = dict(setup_ns=setup,setup_cpu=cpu,select_ns=elapsed,select_cpu=used,
                         apply_ns=wall,apply_cpu=spent,peak=peak_bytes())
            labels = (9600+n if n else 4800)
            context = dict(rep=rep,mode=mode,method=method,sample=sample,missing=missing,
                           training=model['training'],controls=gate.source,limit=gate.decided_percent,
                           cutoff=gate.cutoff,labels=labels,probe_used=n,switched=1-selected,
                           drift=forecast['drift'],prediction=digest(forecast['guarded']),
                           **details,**costs)
            answers[method] = context,forecast['guarded']
        truth = [v['label'] for v in test]
        for key in METHODS:
            context,predictions = answers[key]
            results.append(dict(context,**tally(truth,predictions)))
    return results


def _value(row,k):
    return None if row[k] in (None,'') else float(row[k])


def validate_counts(row):
    tp,tn,fp,fn,hp,hn = (int(row[k]) for k in
                         ('tp','tn','fp','fn','held_positive','held_negative'))
    require(min(tp,tn,fp,fn,hp,hn)>=0 and tp+tn+fp+fn+hp+hn==int(row['total'])==1200
            and hp+hn>=int(row['missing']), 'incomplete decision counts')
    for key,a,b in (('fpr',fp,fp+tn),('overall_fpr',fp,fp+tn+hn),
                    ('precision',tp,tp+fp),('recall',tp,tp+fn),('fnr',fn,tp+fn),
                    ('overall_recall',tp,tp+fn+hp),('hold',hp+hn,1200)):
        require(_value(row,key)==(a/b if b else None),'incorrect denominator '+key)
    return hp+hn


def _validate(row):
    held = validate_counts(row)
    n = PROBES.get(row['method'],0)
    require(int(row['probe_used'])==n and int(row['labels'])==(9600+n if n else 4800),
            'incorrect cost')
    require(int(row['limit'])==(5 if row['method']=='recent5' else 4),'wrong target')
    if n:
        require(0<=int(row['common'])<=n and
                0<=int(row['probe_flags'])<=int(row['probe_negatives'])<=n,'invalid probe')
        if row['reason']:
            require(held==1200 and int(row['scored'])==0,'ignored hold')


def summary(rows,reps=REPS):
    rows = list(rows)
    lookup = {(int(r['rep']),r['mode'],r['method']):r for r in rows}
    require(len(lookup)==len(rows)==len(reps)*len(MODES)*len(METHODS), 'incomplete periods')
    for r in rows:
        _validate(r)
    for i in reps:
        for mode in MODES:
            fixed = lookup[i,mode,'recent4']
            selected = lookup[i,mode,'checked']
            for method in METHODS:
                item = lookup[i,mode,method]
                require(item['sample']==fixed['sample'] and item['missing']==fixed['missing'],
                        'changed evaluation cohort')
                require((int(item['switched'])==0)==(item['training']==fixed['training']),
                        'changed selected period')
                if method in ('score','loss'):
                    require(item['probe']==selected['probe'],'changed probe set')
                if method=='loss':
                    require(item['training']==selected['training'] and
                            (selected['reason'] or item['prediction']==selected['prediction']),
                            'changed selector or predictions')
                if mode=='late':
                    stable = lookup[i,'stable',method]
                    require(all(item[k]==stable[k] for k in
                                ('training','probe','sample','controls','prediction','reason')) and
                            all(item[k]==stable[l] for k,l in (('tp','fp'),('tn','fn'),('fp','tp'),
                                                                ('fn','tn'),('held_negative','held_positive'),
                                                                ('held_positive','held_negative'))),
                            'changed predictions before future labels')
    yield from paired_metrics(lookup,reps,MODES,METHODS,METRICS,('recent4','loss'))


def paired_metrics(lookup,reps,modes,methods,metrics,baselines):
    for mode in modes:
        for method in methods:
            group = [lookup[i,mode,method] for i in reps]
            for metric in metrics:
                values = [_value(r,metric) for r in group]
                data = [v for v in values if v is not None]
                stats = {}
                for baseline in baselines:
                    controls = [_value(lookup[i,mode,baseline],metric) for i in reps]
                    d = [a-b for a,b in zip(values,controls,strict=True) if a is not None and b is not None]
                    stats['paired_'+baseline] = len(d)
                    stats['vs_'+baseline] = round(mean(d),7) if d else None
                    stats['half95_'+baseline] = round(1.96*stdev(d)/len(d)**.5,7) if len(d)>1 else None
                yield dict(mode=mode,method=method,metric=metric,n=len(data),
                           avg=round(mean(data),7) if data else None,**stats,
                           above5=sum(v>.05 for v in data) if data and metric in ('fpr','overall_fpr') else None)


def main(folder):
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(4) as pool:
        for i,group in enumerate(pool.map(evaluate,REPS),1):
            rows.extend(group)
            if i%10==0:
                print(i,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
