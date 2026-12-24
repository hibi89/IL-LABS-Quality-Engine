"""Counterexample study: conditional equality and independently specified outputs."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from statistics import mean,stdev
import sys
from time import perf_counter,process_time

from quality_engine.campaign import Adapter, plan, _execute
from quality_engine.contracts import digest
from quality_engine.equivalence import Equivalence
from quality_engine.explore import Rejected
from quality_engine.local_demo import request
from .paired import save
from .silent import Meter
from .time_exchange import peak_bytes


ARMS = ('none','infer','always','except','absolute')
KINDS = ('normal','one','shared','missing')
SCREENS = (32,64)
REPS = range(2750,2900)
CONTEXT = tuple((k,True) for k in 'abcde')


def fixture(rep, kind, arm, screen):
    if kind not in KINDS or arm not in ARMS:
        raise ValueError('unknown condition')
    target = Random(807001+rep).randrange(31)
    def run(i,row):
        j = sum(1<<k for k,name in enumerate('abcde') if row[name])
        if kind=='missing' and row['f'] and j==target:
            raise Rejected()
        wrong = j==target and (kind=='shared' or kind=='one' and row['f'])
        return {'data':[{'value': 4*j + int(j==31 and row['f']) + 2*int(wrong)}]}
    def reference(i,row,out):
        # Reference knows the business contract, never which point was changed.
        quantity = sum(v for k,v in zip('abcde',(1,2,4,8,16)) if row[k])
        extra = int(all(row.values()))
        return out == {'data':[{'value':quantity*4+extra}]}
    rules = {'infer':Equivalence(reserve=72),
             'always':Equivalence(('f',),False,72),
             'except':Equivalence(('f',),False,72,(('f',CONTEXT),))}
    adapter = Adapter('exceptions','example1',arm,run,
                      oracle=reference if arm=='absolute' else None,pairs=rules.get(arm))
    req = request(seed=812+20*rep,budget=screen+76)|dict(adapter=adapter.name,count=1,
                  rows=[dict.fromkeys('abcdef',False)],dimension=6,screen=screen)
    return req,adapter


def measure(rep,kind,arm,screen):
    req,a = fixture(rep,kind,arm,screen)
    t,cpu = perf_counter(),process_time()
    spec,designs = plan(req,a)
    meter = Meter()
    r = _execute(a,spec,designs,meter)
    ms,cost = (perf_counter()-t)*1000,(process_time()-cpu)*1000
    cases = r['cases']
    assert len(cases)==len({x['input_id'] for x in cases})==screen
    assert 1+screen<=meter.index<=req['budget']
    both = r['pairs'] or {}
    panel = next((p for p in both.get('panels',[]) if p['field']=='f'),{})
    proof = both.get('reproduction') or {}
    fail = r['counts'].get('FAIL',0)
    passed = r['counts'].get('PASS',0)
    assert arm=='absolute' or (not fail and not passed and r['status']=='HOLD')
    alert = (panel['status'] in ('FAIL','CANDIDATE') if panel else
             fail>0 if arm=='absolute' else any(x['signals'] for x in cases))
    # A declared mismatch only counts towards detection if it includes a bad
    # observation. A difference at the allowed exception is a separate alarm.
    target = Random(807001+rep).randrange(31)
    point_seen = {v:digest({name:bool(target&(1<<i)) for i,name in enumerate('abcde')}|{'f':v})
                  for v in (False,True)}
    ids = {x['input_id'] for x in cases}
    exposed = int(set(point_seen.values())<=ids)
    found = (int(bool(fail)) if arm=='absolute' else
             int(bool(panel) and alert and kind=='one' and exposed))
    normal_pair = {digest(dict.fromkeys('abcde',True)|{'f':v}) for v in (False,True)}
    false_alarm = int(bool(panel) and alert and arm!='except' and normal_pair<=ids)
    assert not alert or found or false_alarm
    return dict(rep=rep,kind=kind,arm=arm,screen=screen,paid=screen+1,
                found=found,false_alarm=false_alarm,exposed=exposed,
                inputs=digest([x['input_id'] for x in cases]),
                outputs=digest([x['observation_id'] for x in cases]),
                alerted=int(alert),alert_axes=both.get('candidates',0),
                held=int(panel.get('status')=='HOLD'),observed_pass=int(r['status']=='OBSERVED_PASS'),
                failed_points=fail,passed_points=passed,other=screen-fail-passed,
                exempt=both.get('exempt',0),compared=panel.get('compared',0),
                mismatches=panel.get('differences',0),
                reproduced=int(proof.get('reason')=='reproduced'),
                minimal=int(proof.get('minimality')=='smallest_within_changes'),
                followup=meter.index-screen-1,ms=round(ms,4),cpu_ms=round(cost,4),peak=peak_bytes())


def evaluate(rep):
    out = []
    for kind in KINDS:
        for size in SCREENS:
            shift = rep%len(ARMS)
            rows = [measure(rep,kind,arm,size) for arm in ARMS[shift:]+ARMS[:shift]]
            assert len({(x['inputs'],x['outputs']) for x in rows})==1
            out.extend(rows)
    return out


def summary(rows):
    groups = {(int(x['rep']),x['kind'],x['arm'],int(x['screen'])):x for x in rows}
    if len(groups)!=len(rows) or len(groups)!=len(REPS)*len(KINDS)*len(ARMS)*len(SCREENS):
        raise ValueError('incomplete population')
    for kind in KINDS:
        for screen in SCREENS:
            control = [groups[r,kind,'always',screen] for r in REPS]
            for arm in ARMS:
                new = [groups[r,kind,arm,screen] for r in REPS]
                for a,b in zip(control,new,strict=True):
                    if (a['inputs']!=b['inputs'] or a['outputs']!=b['outputs']
                            or int(b['paid'])!=screen+1 or not 0<=int(b['followup'])<=75):
                        raise ValueError('acquisition changed')
                    if arm!='absolute' and (int(b['other'])!=screen or int(b['observed_pass'])):
                        raise ValueError('unsupported point verdict')
                    if int(b['found']) and kind not in ('one','shared'):
                        raise ValueError('no ground truth for detection')
                    if arm=='except' and (int(b['false_alarm']) or
                            int(b['found'])!=int(kind=='one' and int(b['exposed']))):
                        raise ValueError('target mismatch')
                    if screen==64:
                        if arm=='except' and (int(b['exempt'])!=1 or int(b['alerted'])!=int(kind=='one')
                                or int(b['held'])!=int(kind=='missing')):
                            raise ValueError('unexpected conditional result')
                        if arm=='absolute' and (int(b['failed_points'])!={'one':1,'shared':2}.get(kind,0)
                                or int(b['observed_pass'])!=int(kind=='normal')):
                            raise ValueError('unexpected independent contract')
                diff = [100*(int(x['alerted'])-int(y['alerted'])) for x,y in zip(new,control,strict=True)]
                yield dict(kind=kind,arm=arm,screen=screen,n=len(new),
                           delta=round(mean(diff),4),half95=round(1.96*stdev(diff)/len(diff)**.5,4),
                           **{k:sum(int(x[k]) for x in new) for k in (
                           'alerted','found','false_alarm','exposed','alert_axes','held','observed_pass','failed_points','passed_points',
                           'other','exempt','compared','mismatches','reproduced','minimal')},
                           **{k:round(mean(float(x[k]) for x in new),4) for k in (
                           'followup','ms','cpu_ms')},worker_peak_max=max(int(x['peak']) for x in new))


def main(folder):
    if not __debug__:
        raise RuntimeError('assertions required')
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(2) as executor:
        for i,group in enumerate(executor.map(evaluate,REPS),1):
            rows.extend(group)
            if i%10==0:
                print(i,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
