"""Keep the final inputs fixed while changing what can be known before prediction."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
import sys

from quality_engine import current, recurrence
from quality_engine.contracts import digest, require
from quality_engine.drift import Panel
from .local_study import forecast, recalibrate
from .paired import save
from .period_study import draw, paired_metrics, validate_counts
from .time_exchange import peak_bytes
from .window_study import tally, timed

REPS = range(14300,14450)
ALERTS = ('late','release','contract')
MARKED = ('release','contract','benign')
MODES = ('stable','inverted','local','tails','ties','missing','wide','skew',*ALERTS,'benign')
METHODS = ('recent4','checked','local','fresh','global','bound','renewed')
METRICS = ('fpr','overall_fpr','precision','recall','fnr','overall_recall','hold','held_positive',
           'held_negative','brier','ece','drift','missing','decided_controls','control_flags',
           'labels','setup_ns','setup_cpu','select_ns','select_cpu','refresh_ns','refresh_cpu',
           'apply_ns','apply_cpu','peak')


def scope(mode):
    return current.Scope.capture(release=b'b' if mode in ('release','benign') else b'a',
        inputs=b'range-v1',contract=b'two' if mode=='contract' else b'one',sensor=b'meter-v1')


def cohort(rep,t,mode):
    require(t in (4,5,6,7,8) and mode in MODES,'unexpected current sample')
    rng = Random(2700000+t*100000+rep)
    rows = []
    for i in range(240 if t in (4,6) else 1200):
        x,u = rng.random(),rng.random()
        if mode=='skew':
            x = x**1.5
        p = abs(2*x-1)**3 if mode=='tails' else x**2 if mode=='skew' else x**3
        flipped = (mode=='inverted' or (mode=='local' and .78<=x<.94)
                   or (mode=='wide' and .60<=x<.9) or (mode in ALERTS and t>=6))
        score = round(x,1) if mode=='ties' else x
        if i%31==0 or (mode=='missing' and i%2==0):
            score = None
        rows.append(dict(id=f'scope.{rep}.{t}.{i}',score=score,label=(u<p)!=flipped))
    return Panel(t,rows)


def label_cost(mode,method):
    if method=='recent4':
        return 4800
    if method=='fresh':
        return 1440
    if method=='checked':
        return 9840
    return 11040+1440*int(method=='renewed' and mode in MARKED)


def evaluate(rep):
    a,b,c,d = (draw(rep,t,'stable') for t in range(4))
    pairs = [(a,b),(c,d)]
    archives = {}
    for i in (rep%2,1-rep%2):
        archives[i] = timed(lambda:recurrence.prepare(pairs[i:]))
    previous_scope = scope('stable')
    output = []
    for j,mode in enumerate(MODES):
        before = [cohort(rep,t,mode) for t in (4,5)]
        initial = [current.Sample(p,previous_scope) for p in before]
        target = scope(mode)
        bank,setup,cpu = archives[0]
        bound,original_ns,original_cpu = timed(
            lambda:current.calibrate(bank,*initial,as_of=6,target=target))
        changed = bool(bound[2].differences)
        require(changed==(mode in MARKED),'unexpected scope transition')
        renewed,extra,extra_cpu = bound,0,0
        if changed:
            recent = [current.Sample(cohort(rep,t,mode),target) for t in (6,7)]
            renewed,extra,extra_cpu = timed(
                lambda:current.calibrate(bank,*recent,as_of=8,target=target,previous=bound))
        test = cohort(rep,8,mode).rows
        items = [dict(id=r['id'],score=r['score']) for r in test]
        sample = digest(items)
        missing = sum(v['score'] is None for v in items)
        rotate = (rep+j)%len(METHODS)
        saved = {}
        for key in METHODS[rotate:]+METHODS[:rotate]:
            setup_ns,setup_cpu = setup,cpu
            refresh_ns,refresh_cpu = 0,0
            if key in ('bound','renewed'):
                calibration = bound if key=='bound' else renewed
                elapsed,used = original_ns,original_cpu
                if key=='renewed':
                    refresh_ns,refresh_cpu = extra,extra_cpu
                clock = 8 if key=='renewed' and changed else 6
                result,wall,spent = timed(lambda:current.apply(*calibration,items,at=clock,target=target))
            else:
                clock = 6
                if key=='recent4':
                    latest,setup_ns,setup_cpu = archives[1]
                    calibration,elapsed,used = (latest[0].model,latest[0].gate,None),0,0
                else:
                    controls = before[1] if key!='checked' else None
                    if key=='fresh':
                        setup_ns,setup_cpu = 0,0
                    calibration,elapsed,used = timed(
                        lambda:recalibrate(key,None if key=='fresh' else bank,before[0],controls))
                result,wall,spent = timed(lambda:forecast(calibration,items))
            model,gate,evidence = calibration
            reason = 'unsupported_controls' if gate.cutoff is None else None
            if evidence is not None:
                reason = evidence.reason
            predictions = result['guarded']
            costs = dict(setup_ns=setup_ns,setup_cpu=setup_cpu,select_ns=elapsed,select_cpu=used,
                         refresh_ns=refresh_ns,refresh_cpu=refresh_cpu,apply_ns=wall,
                         apply_cpu=spent,peak=peak_bytes())
            entry = dict(rep=rep,mode=mode,method=key,clock=clock,sample=sample,missing=missing,
                         training=model['training'],probe=(None if key=='recent4' else
                             evidence.selection.probe if key in ('bound','renewed') else digest(before[0].rows)),
                         controls=gate.source,limit=gate.decided_percent,cutoff=gate.cutoff,reason=reason,
                         labels=label_cost(mode,key),drift=result['drift'],control_flags=gate.control_flags,
                         decided_controls=gate.decided_controls,prediction=digest(predictions),
                         revision=digest(vars(target)),initial_revision=digest(vars(previous_scope)),
                         **costs)
            saved[key] = entry,predictions
        truth = [r['label'] for r in test]
        for method in METHODS:
            entry,predictions = saved[method]
            output.append(dict(entry,**tally(truth,predictions)))
    return output


def validate_row(row):
    held = validate_counts(row)
    method,mode = row['method'],row['mode']
    require(mode in MODES and method in METHODS and int(row['limit'])==4,'unknown scenario')
    extra = method=='renewed' and mode in MARKED
    require(int(row['clock'])==(8 if extra else 6) and int(row['labels'])==label_cost(mode,method)
            and (int(row['refresh_ns'])>0)==extra,'incorrect use of fresh labels')
    require((row['revision']!=row['initial_revision'])==(mode in MARKED)
            and row['revision']==digest(vars(scope(mode))),'unexpected change marker')
    require((row['reason']=='scope_changed')==(mode in MARKED and method=='bound'),
            'missed or unexpected lock')
    if row['reason']:
        require(held==1200 and int(row['scored'])==0,'released a held score')


def summary(rows,reps=REPS):
    rows = list(rows)
    lookup = {(int(r['rep']),r['mode'],r['method']):r for r in rows}
    require(len(lookup)==len(rows)==len(reps)*len(MODES)*len(METHODS),'missing decision set')
    for row in rows:
        validate_row(row)
    for i in reps:
        for mode in MODES:
            base = lookup[i,mode,'global']
            for key in METHODS:
                r = lookup[i,mode,key]
                require(r['sample']==base['sample'] and r['missing']==base['missing'],'changed test')
                extra = key=='renewed' and mode in MARKED
                if key!='recent4':
                    require((r['probe']!=base['probe'])==extra,'probe mismatch')
                if key not in ('recent4','checked'):
                    require((r['controls']!=base['controls'])==extra,'control mismatch')
                if key in ('bound','renewed') and mode not in MARKED:
                    require(r['prediction']==base['prediction'],'unchanged scope altered prediction')
                if mode in (*ALERTS,'benign') and not extra:
                    stable = lookup[i,'stable',key]
                    require(all(r[k]==stable[k] for k in ('sample','probe','training','controls')),
                            'repeated conditions changed training data')
                    if key!='bound' or mode=='late':
                        require(r['prediction']==stable['prediction'],'unobservable future leaked')
                        if mode in ALERTS:
                            require(all(r[k]==stable[v] for k,v in
                                        (('tp','fp'),('tn','fn'),('fp','tp'),('fn','tn'),
                                         ('held_positive','held_negative'),('held_negative','held_positive'))),
                                    'future labels are not reversed')
    yield from paired_metrics(lookup,reps,MODES,METHODS,METRICS,('checked','local','global'))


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
