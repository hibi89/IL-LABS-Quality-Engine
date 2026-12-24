"""Frozen period routing on one probe, a separate calibration set and a future evaluation."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

from quality_engine import local_calibration as local
from quality_engine import recurrence
from quality_engine.calibration import fit
from quality_engine.contracts import digest, require
from quality_engine.drift import Panel
from quality_engine.risk import decided_gate, triage
from .paired import save
from .period_study import draw, paired_metrics, validate_counts
from .time_exchange import peak_bytes
from .window_study import MODES, tally, timed

REPS = range(9600,9750)
CALIBRATED = ('global','forced','local','fresh')
METHODS = ('recent4','checked','long',*CALIBRATED)
METRICS = ('fpr','overall_fpr','precision','recall','overall_recall','fnr','hold',
           'held_positive','held_negative','brier','ece','missing','drift','common',
           'from_old','from_recent','withheld','unknown','decided_controls','control_flags',
           'labels','setup_ns','setup_cpu','select_ns','select_cpu','apply_ns','apply_cpu','peak')


def recalibrate(method,bank,probe,controls,*,bins=12):
    """At this point the evaluation cohort has not been supplied."""
    if method in ('forced','local'):
        return local.route(bank,probe,controls,as_of=6,uniform=method=='local')
    if method in ('checked','long'):
        return recurrence.choose(bank,probe,as_of=6,max_age=7,max_probe_age=2)
    require(method in ('global','fresh') and (probe.at,controls.at)==(4,5),'invalid calibration')
    recent = fit(probe.rows,bins=bins,minimum=10)
    if method=='fresh':
        model = recent
    else:
        chosen,_,selection = recurrence.choose(bank,probe,as_of=6,max_age=7,max_probe_age=2,rule='loss')
        require(selection.reason is None,'not enough evidence for single-period calibration')
        model = dict(chosen,ids=sorted(selection.earlier_ids),
                     score_counts=[n for n,_ in recent['counts']])
    return model,decided_gate(model,controls.rows,percent=4,ordering='local'),None


def forecast(calibration,items):
    model,gate,info = calibration
    if type(info) is recurrence.Selection:
        return recurrence.apply(*calibration,items,at=6)
    if type(info) is local.Routing:
        return local.apply(*calibration,items,at=6)
    answer = triage(model,gate,items)
    if gate.cutoff is None:
        answer['guarded'] = [dict(decision=None,probability=None,reason='unsupported_controls')
                             for _ in items]
    return answer


def count(method):
    history = 0 if method=='fresh' else 4800 if method=='recent4' else 9600
    pilot = 0 if method=='recent4' else 1200 if method=='long' else 240
    controls = 1200 if method in CALIBRATED else 0
    return history,pilot,controls


def evaluate(rep):
    a,b,c,d = (draw(rep,t,'stable') for t in range(4))
    pairs = [(a,b),(c,d)]
    archive = {}
    for i in (rep%2,1-rep%2):
        archive[i] = timed(lambda:recurrence.prepare(pairs[i:]))
    results = []
    for j,mode in enumerate(MODES):
        pilot = draw(rep,4,mode)
        controls = Panel(5,draw(rep+20000,4,mode).rows)
        # The late shift only changes future labels. The control generator still uses t=4.
        test = draw(rep,5,mode).rows
        items = [dict(id=v['id'],score=v['score']) for v in test]
        sample = digest(items)
        missing = sum(v['score'] is None for v in items)
        rotate = (rep+j)%len(METHODS)
        answers = {}
        for method in METHODS[rotate:]+METHODS[:rotate]:
            previous,n,extra = count(method)
            bank,setup,cpu = archive[int(method=='recent4')] if previous else (None,0,0)
            probe = Panel(4,pilot.rows[:n])
            if n:
                config,elapsed,used = timed(lambda:recalibrate(method,bank,probe,controls if extra else None))
            else:
                config,elapsed,used = (bank[0].model,bank[0].gate,None),0,0
            model,gate,info = config
            answer,wall,spent = timed(lambda:forecast(config,items))
            stats = dict.fromkeys(('common','from_old','from_recent','withheld','unknown','bins'))
            reason = 'unsupported_controls' if gate.cutoff is None else None
            if info is not None:
                reason = info.reason
                stats.update(common=info.common)
            if type(info) is local.Routing:
                stats.update(from_old=info.selected_bins.count(0),from_recent=info.selected_bins.count(1),
                             withheld=info.selected_bins.count(None),unknown=info.withheld.count('unfamiliar'),
                             bins=''.join('-' if i is None else str(i) for i in info.selected_bins))
            costs = dict(setup_ns=setup,setup_cpu=cpu,select_ns=elapsed,select_cpu=used,
                         apply_ns=wall,apply_cpu=spent,peak=peak_bytes())
            log = dict(rep=rep,mode=mode,method=method,sample=sample,missing=missing,reason=reason,
                       training=model['training'],probe=digest(probe.rows) if n else None,
                       controls=gate.source,limit=gate.decided_percent,cutoff=gate.cutoff,
                       control_flags=gate.control_flags,decided_controls=gate.decided_controls,
                       labels=previous+n+extra,probe_used=n,fresh_controls=extra,
                       drift=answer['drift'],prediction=digest(answer['guarded']),**stats,**costs)
            answers[method] = log,answer['guarded']
        truth = [v['label'] for v in test]
        for method in METHODS:
            entry,prediction = answers[method]
            results.append(dict(entry,**tally(truth,prediction)))
    return results


def validate_row(row):
    held = validate_counts(row)
    method = row['method']
    require(method in METHODS and row['mode'] in MODES,'unexpected population or method')
    hist,n,extra = count(method)
    require(int(row['limit'])==4 and int(row['labels'])==hist+n+extra and
            int(row['probe_used'])==n and int(row['fresh_controls'])==extra,'label cost changed')
    require(bool(row['probe'])==bool(n) and bool(row['controls']),'missing provenance')
    require(0<=int(row['control_flags'])<=int(row['decided_controls'])<=extra+(0 if extra else 2400),
            'invalid control counts')
    if row['reason']:
        require(held==1200 and int(row['scored'])==0,'ignored global hold')
    if method in ('local','forced'):
        bits = row['bins']
        require(len(bits)==12 and set(bits)<={'-','0','1'} and
                all(bits.count(v)==int(row[k]) for v,k in
                    (('0','from_old'),('1','from_recent'),('-','withheld'))),'invalid routing counts')
        require(0<=int(row['unknown'])<=int(row['withheld']) and
                (method=='local' or not int(row['unknown'])) and 0<=int(row['common'])<=n,
                'invalid unknown bin')
    else:
        require(not row['bins'],'unexpected routing evidence')


def summary(rows,reps=REPS):
    rows = list(rows)
    lookup = {(int(r['rep']),r['mode'],r['method']):r for r in rows}
    require(len(lookup)==len(rows)==len(reps)*len(MODES)*len(METHODS),'missing observation')
    for r in rows:
        validate_row(r)
    for i in reps:
        for mode in MODES:
            selected = lookup[i,mode,'local']
            forced = lookup[i,mode,'forced']
            require(all(a=='-' or a==b for a,b in zip(selected['bins'],forced['bins'],strict=True))
                    and int(selected['withheld'])-int(forced['withheld'])==int(selected['unknown']),
                    'removing uniform alternative also changed supported bins')
            for method in METHODS:
                item = lookup[i,mode,method]
                require(all(item[k]==selected[k] for k in ('sample','missing')),'changed test')
                if method in CALIBRATED:
                    require(item['controls']==selected['controls'],'different new controls')
                if method in CALIBRATED or method=='checked':
                    require(item['probe']==selected['probe'],'different pilot')
                if mode=='late':
                    baseline = lookup[i,'stable',method]
                    require(all(item[k]==baseline[k] for k in
                                ('training','probe','sample','controls','bins','prediction','reason'))
                            and all(item[k]==baseline[l] for k,l in
                                    (('tp','fp'),('tn','fn'),('fp','tp'),('fn','tn'),
                                     ('held_negative','held_positive'),('held_positive','held_negative'))),
                            'future labels influenced selection')
    yield from paired_metrics(lookup,reps,MODES,METHODS,METRICS,('checked','global','forced','fresh'))


def main(folder,reps=REPS,workers=4):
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
