"""Order sensitivity on identical labeled multisets. No future labels reach a selector."""
from fractions import Fraction
from pathlib import Path
from random import Random
from statistics import mean, stdev
import sys

from quality_engine.contracts import digest, require
from quality_engine.drift import Panel
from quality_engine.recurrence import _brier, apply, choose, prepare
from quality_engine.risk import triage
from .paired import save
from .time_exchange import peak_bytes
from .window_study import timed, tally

REPS = range(11800,11950)
POSITIVES = (47,48,49)
FUTURES = ('aligned','old','recent')
METHODS = ('serial','exact','rowwise','checked')


def history(t):
    return Panel(t,[dict(id=f'h{t}.{i}',score=.9 if i<240 else .1,label=i<240 and t<2)
                    for i in range(600)])


def pilot(rep,k):
    rows = [dict(id=f'pilot.{i}',score=.9 if i<96 else .1,label=i<k) for i in range(240)]
    Random(833000+rep).shuffle(rows)
    return Panel(4,rows)


def losses(archive,probe,method):
    if method=='exact':
        totals = [[0,0],[0,0]]
        for row in probe.rows:
            bucket = totals[int(row['score']>=.5)]
            bucket[0] += 1
            bucket[1] += int(row['label'])
        return tuple(_brier(p.model['counts'],totals) for p in archive)

    def score(p):
        rates = [(Fraction(a+1,n+2) if method=='rowwise' else (a+1)/(n+2))
                 for n,a in p.model['counts']]
        return sum((rates[int(r['score']>=.5)]-r['label'])**2 for r in probe.rows)/len(probe.rows)
    return tuple(map(score,archive))


def evaluate(rep,bank,setup,cpu):
    rows = []
    items = [dict(id=f'eval.{rep}.{j}',score=.9 if j<240 else .1) for j in range(600)]
    sample = digest(items)
    for k in POSITIVES:
        probe = pilot(rep,k)
        answers = {}
        turn = (rep+k)%len(METHODS)
        for method in METHODS[turn:]+METHODS[:turn]:
            if method=='checked':
                selection,elapsed,used = timed(lambda:choose(bank,probe,as_of=5,max_age=6))
                evidence = selection[-1]
                selected,values = evidence.selected,evidence.losses
                result,wall,spent = timed(lambda:apply(*selection,items,at=5))
                reason = evidence.reason
            else:
                values,elapsed,used = timed(lambda:losses(bank,probe,method))
                selected = min(range(2),key=lambda i:(values[i],-i))
                chosen = bank[selected]
                result,wall,spent = timed(lambda:triage(chosen.model,chosen.gate,items))
                reason = None
            pred = result['guarded']
            entry = dict(rep=rep,k=k,method=method,probe=digest(probe.rows),sample=sample,
                         selected=selected,old_loss=float(values[0]),recent_loss=float(values[1]),
                         reason=reason,prediction=digest(pred),setup_ns=setup,setup_cpu=cpu,
                         select_ns=elapsed,select_cpu=used,apply_ns=wall,apply_cpu=spent,
                         labels=2640,peak=peak_bytes())
            answers[method] = entry,pred
        # Odd k has half an expected extra case. Alternate rounding on paired seeds.
        aligned = (240*k+48*(rep%2))//96
        for name,n in zip(FUTURES,(aligned,240,0),strict=True):
            truth = [i<n for i in range(600)]
            for method in METHODS:
                entry,pred = answers[method]
                rows.append(dict(entry,future=name,**tally(truth,pred)))
    return rows


def _value(r,key):
    return None if r[key] in (None,'') else float(r[key])


def _validate(r):
    rep,k,method = int(r['rep']),int(r['k']),r['method']
    expected = int(k<=48)
    selected = int(r['selected'])
    require(selected in (0,1) and k in POSITIVES and method in METHODS,'bad selection')
    if method!='serial':
        require(expected==selected and (k==48)==(float(r['old_loss'])==float(r['recent_loss'])),
                'exact ordering differs from independent answer')
    require(int(r['labels'])==2640 and int(r['total'])==600,'changed cost')
    held = method=='checked'
    require((r['reason']=='contradictory_probe') if held else not r['reason'],'changed hold')
    n = dict(aligned=(240*k+48*(rep%2))//96,old=240,recent=0)[r['future']]
    counts = tuple(int(r[v]) for v in ('tp','tn','fp','fn','held_positive','held_negative'))
    expected_counts = ((0,0,0,0,n,600-n) if held else
                       (0,600-n,0,n,0,0) if selected else (n,360,240-n,0,0,0))
    require(counts==expected_counts and int(r['scored'])==(0 if held else 600),'bad confusion counts')
    tp,tn,fp,fn,hp,hn = counts
    for key,a,b in (('fpr',fp,fp+tn),('overall_fpr',fp,600-n),('precision',tp,tp+fp),
                    ('overall_recall',tp,n),('recall',tp,tp+fn),('fnr',fn,tp+fn),
                    ('hold',hp+hn,600)):
        require(_value(r,key)==(a/b if b else None),'incorrect denominator '+key)


def summary(rows,reps=REPS):
    rows = list(rows)
    index = {(int(r['rep']),int(r['k']),r['future'],r['method']):r for r in rows}
    require(len(index)==len(rows)==len(reps)*len(POSITIVES)*len(FUTURES)*len(METHODS),'missing trial')
    for r in rows:
        _validate(r)
    for i in reps:
        for k in POSITIVES:
            ref = index[i,k,'aligned','rowwise']
            for f in FUTURES:
                for key in METHODS:
                    item = index[i,k,f,key]
                    require(all(item[k0]==ref[k0] for k0 in ('probe','sample')),'changed cohorts')
                    require(all(item[c]==index[i,k,'aligned',key][c]
                                for c in ('prediction','selected','old_loss','recent_loss')),
                            'future labels changed prediction')
                    if key!='serial':
                        require(all(item[c]==ref[c] for c in ('old_loss','recent_loss','selected')),
                                'not identical to independent fractions')
                    if key=='exact':
                        require(item['prediction']==ref['prediction'],'different decisions')
    for k in POSITIVES:
        for f in FUTURES:
            for method in METHODS:
                own = [index[i,k,f,method] for i in reps]
                errors = [int(int(r['selected'])!=int(k<=48)) for r in own]
                def avg(key):
                    values = [v for r in own if (v:=_value(r,key)) is not None]
                    return round(mean(values),8) if values else None
                output = {}
                for tag in ('overall_fpr','overall_recall','select_ns'):
                    deltas = []
                    for i,r in zip(reps,own,strict=True):
                        a,b = _value(r,tag),_value(index[i,k,f,'serial'],tag)
                        if a is not None and b is not None:
                            deltas.append(a-b)
                    output[tag+'_n'] = len(deltas)
                    output[tag+'_delta'] = round(mean(deltas),8) if deltas else None
                    output[tag+'_half'] = (round(1.96*stdev(deltas)/len(deltas)**.5,8)
                                           if len(deltas)>1 else None)
                yield dict(k=k,future=f,method=method,n=len(own),wrong=sum(errors),
                           earlier=sum(int(r['selected'])==0 for r in own),
                           **{key:avg(key) for key in ('fpr','overall_fpr','precision','recall','fnr',
                              'overall_recall','hold','setup_ns','setup_cpu','select_ns','select_cpu',
                              'apply_ns','apply_cpu')},peak=max(int(r['peak']) for r in own),**output)


def main(folder,reps=REPS):
    folder.mkdir(exist_ok=False)
    a,b,c,d = map(history,range(4))
    bank,setup,cpu = timed(lambda:prepare([(a,b),(c,d)],bins=2))
    rows = [r for i in reps for r in evaluate(i,bank,setup,cpu)]
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows,reps))


if __name__=='__main__':
    main(Path(sys.argv[1]))
