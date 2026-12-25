"""A one-look, separate labeled sample ahead of identical future cohorts."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
import sys

from quality_engine import current,monitor,recurrence
from quality_engine.contracts import digest,require
from quality_engine.drift import Panel
from .paired import save
from .period_study import draw,paired_metrics,validate_counts
from .scope_study import scope
from .time_exchange import peak_bytes
from .window_study import tally,timed

REPS = range(18100,18250)
MODES = ('stable','inverted','ties','missing','abrupt','local','upper','tails','temporary','late','low')
SIZES = {'hold120':120,'sample60':60,'sample120':120,'sample240':240}
METHODS = ('locked',*SIZES,'always')
METRICS = ('fpr','overall_fpr','precision','recall','fnr','overall_recall','hold','held_positive',
           'held_negative','brier','ece','drift','missing','labels','extra_labels','signal','renewed',
           'unavailable','decided','flags','decided_controls','control_flags','setup_ns','setup_cpu',
           'select_ns','select_cpu','inspect_ns','inspect_cpu','refresh_ns','refresh_cpu',
           'apply_ns','apply_cpu','peak')


def cohort(rep,t,mode,*,alarm=False):
    require(mode in MODES and t in (4,5,6,7,8) and (not alarm or t==6),'invalid period')
    suffix = 9 if alarm else t
    rng = Random(13000000+suffix*100000+rep)
    output = []
    for i in range(240 if t in (4,6) else 1200):
        x,u = rng.random(),rng.random()
        chance = abs(2*x-1)**3 if mode=='tails' and t>=6 else x**3
        changed = (mode=='inverted' or (t>=6 and (mode=='abrupt' or
                   (mode=='local' and .78<=x<.94) or (mode=='upper' and x>=.94) or
                   (mode=='temporary' and alarm) or (mode=='late' and t==8) or
                   (mode=='low' and x<.30))))
        score = round(x,1) if mode=='ties' else x
        if i%31==0 or (mode=='missing' and i%2==0):
            score = None
        output.append(dict(id=f'watch.{rep}.{suffix}.{i}',score=score,label=(u<chance)!=changed))
    return Panel(t,output)


def evaluate(rep):
    a,b,c,d = [draw(rep,t,'stable') for t in range(4)]
    archive,setup,cpu = timed(lambda:recurrence.prepare([(a,b),(c,d)]))
    stamp = scope('stable')
    result = []
    for j,mode in enumerate(MODES):
        def sample(t):
            return current.Sample(cohort(rep,t,mode),stamp)
        first,second = sample(4),sample(5)
        base,chosen,work = timed(lambda:current.calibrate(archive,first,second,as_of=6,target=stamp))
        checks = {}
        for size in monitor.SIZES:
            labels = cohort(rep,6,mode,alarm=True).rows[:size]
            probe = current.Sample(Panel(6,labels),stamp)
            checks[size] = timed(lambda:monitor.inspect(*base,probe,size=size,target=stamp))
        new,controls = sample(6),sample(7)
        test = cohort(rep,8,mode).rows
        items = [dict(id=r['id'],score=r['score']) for r in test]
        missing = sum(x['score'] is None for x in items)
        sample_id = digest(items)
        before = digest([first.panel.rows,second.panel.rows])
        start = (rep+j)%len(METHODS)
        pending = []
        for name in METHODS[start:]+METHODS[:start]:
            inspect_ns = inspect_cpu = refresh_ns = refresh_cpu = 0
            size = SIZES.get(name,0)
            if size:
                selected,inspect_ns,inspect_cpu = checks[size]
                history = selected[2]
                signal = int(history.alarm is True)
                fields = dict(probe=history.source,negatives=history.negatives,decided=history.decided,
                              flags=history.flags,signal=signal,unavailable=int(history.alarm is None))
                refresh = name!='hold120' and history.reason=='negative_alarm'
                if refresh:
                    selected,refresh_ns,refresh_cpu = timed(lambda:monitor.renew(
                        archive,selected,new,controls,as_of=8,target=stamp))
                module = monitor
            else:
                fields = dict(probe=None,negatives=None,decided=None,flags=None,signal=0,unavailable=0)
                refresh = name=='always'
                selected = base
                if refresh:
                    selected,refresh_ns,refresh_cpu = timed(lambda:current.calibrate(
                        archive,new,controls,as_of=8,target=stamp,previous=base))
                module = current
            model,gate,evidence = selected
            values,elapsed,used = timed(lambda:module.apply(
                *selected,items,at=evidence.as_of,target=stamp))
            decisions = values['guarded']
            extra = size+1440*int(refresh)
            record = dict(rep=rep,mode=mode,method=name,clock=evidence.as_of,sample=sample_id,
                          initial=before,missing=missing,labels=11040+extra,extra_labels=extra,
                          size=size,renewed=int(refresh),controls=gate.source,learner=gate.learner,
                          decided_controls=gate.decided_controls,control_flags=gate.control_flags,
                          prediction=digest(decisions),drift=values['drift'],reason=evidence.reason,
                          setup_ns=setup,setup_cpu=cpu,select_ns=chosen,select_cpu=work,
                          inspect_ns=inspect_ns,inspect_cpu=inspect_cpu,refresh_ns=refresh_ns,
                          refresh_cpu=refresh_cpu,apply_ns=elapsed,apply_cpu=used,peak=peak_bytes(),
                          **fields)
            pending.append((record,decisions))
        # Evaluation labels only reach the retrospective scorer.
        truth = [r['label'] for r in test]
        result.extend(dict(r,**tally(truth,outcomes)) for r,outcomes in pending)
    return result


def validate(row):
    held = validate_counts(row)
    name = row['method']
    size = SIZES.get(name,0)
    require(name in METHODS and row['mode'] in MODES and int(row['size'])==size,'unknown option')
    signal,absent,renewed = (int(row[k]) for k in ('signal','unavailable','renewed'))
    if size:
        n,k = int(row['decided']),int(row['flags'])
        require(0<=k<=n<=int(row['negatives'])<=size and row['probe'],'wrong sample support')
        tail = monitor.upper_tail(n,k)
        require(signal==int(tail is not None and 20*tail<=1) and absent==int(n==0),
                'inconsistent tail decision')
        if n==0 or (signal and name=='hold120'):
            require(held==1200 and not renewed,'ignored insufficient or alarming evidence')
    else:
        require(not signal and not absent and not row['probe'] and
                all(row[k] in ('',None) for k in ('decided','flags','negatives')),'extra labels')
    require(renewed==int(name=='always' or (signal and name!='hold120')) and
            int(row['clock'])==6+2*renewed and int(row['extra_labels'])==size+1440*renewed
            and int(row['labels'])==11040+int(row['extra_labels']),'wrong time or charge')
    require((int(row['inspect_ns'])>0)==bool(size) and
            (int(row['refresh_ns'])>0)==bool(renewed) and int(row['apply_ns'])>0,'missing timings')
    if row['reason']:
        require(held==1200,'blocked decision leaked')


def summary(rows,reps=REPS):
    rows = list(rows)
    index = {(int(r['rep']),r['mode'],r['method']):r for r in rows}
    require(len(index)==len(rows)==len(reps)*len(MODES)*len(METHODS),'missing pairs')
    for r in rows:
        validate(r)
    for i in reps:
        for mode in MODES:
            base = index[i,mode,'locked']
            for method in METHODS:
                r = index[i,mode,method]
                renewed = bool(int(r['renewed']))
                fixed = index[i,mode,'always'] if renewed else base
                require(all(r[k]==base[k] for k in ('sample','initial','missing')),'unmatched inputs')
                require(r['controls']==fixed['controls'] and r['learner']==fixed['learner'],
                        'wrong model or reference')
                if not r['reason']:
                    require(r['prediction']==fixed['prediction'],'changed forecast without evidence')
                if method=='hold120':
                    peer = index[i,mode,'sample120']
                    require(all(r[k]==peer[k] for k in ('probe','flags','decided','signal')),
                            'different warning samples')
                if mode=='late':
                    stable = index[i,'stable',method]
                    require(all(r[k]==stable[k] for k in ('sample','initial','probe','signal','controls',
                                                           'learner','prediction')),'future label leakage')
                    require(all(r[a]==stable[b] for a,b in (('tp','fp'),('fp','tp'),('fn','tn'),
                                     ('tn','fn'),('held_positive','held_negative'),
                                     ('held_negative','held_positive'))),'late labels not reversed')
    yield from paired_metrics(index,reps,MODES,METHODS,METRICS,('locked','hold120','always'))


def main(folder,reps=REPS,workers=3):
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(workers) as pool:
        for i,group in enumerate(pool.map(evaluate,reps),1):
            rows.extend(group)
            if i%10==0:
                print(i,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows,reps))


if __name__=='__main__':
    main(Path(sys.argv[1]))
