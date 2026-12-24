"""Exhaustive four-way contrast of optional repair rechecks with actual ledgers."""
from dataclasses import replace
from pathlib import Path
from statistics import mean, median
from tempfile import TemporaryDirectory
from time import perf_counter,process_time
import sys

from quality_engine.campaign import audit
from quality_engine.campaign_report import export
from quality_engine.contracts import digest
from quality_engine.local_demo import quota_candidate, request
from quality_engine.receipt import verify_run
from .paired import save
from .time_exchange import peak_bytes

ARMS = ('all','reuse','stop','both')
POINTS = (None,*range(16))


def measure(point, mode, temp):
    req = request(budget=112) | dict(count=1,rows=[dict.fromkeys('abcd',False)],screen=16)
    a = quota_candidate(point,recheck=True)
    calls, fixed = [], []
    def original(i, row):
        calls.append(row)
        return a.run(i,row)
    def runner(path, row):
        fixed.append((digest(row), path.read_bytes()==a.candidate.change))
        return a.candidate.runner(path,row)
    c = replace(a.candidate,runner=runner,reuse_fixed=mode in ('reuse','both'),
                stop_on_regression=mode in ('stop','both'))
    target = replace(a,run=original,candidate=c)
    folder = temp/(str(point)+'-'+mode)
    t,cpu = perf_counter(),process_time()
    out = audit(req,target,folder)
    ms,used = 1000*(perf_counter()-t),1000*(process_time()-cpu)
    export(folder,out)
    receipt = verify_run(folder)
    proof = out['repair']
    extra = proof['recheck']
    actual = receipt['calls']
    assert receipt['state']=='HOLD' and receipt['consistency']=='VERIFIED'
    assert actual==len(calls)+len(fixed)==out['costs']['calls']<=112
    assert proof['unchanged'] and proof['integrity']
    # Point 7 deliberately leaves the original trigger broken on both changed copies.
    assert proof['link']['verified']==(point!=7)
    assert len(proof['link']['checks'])==4
    assert all(x['valid']==(x['original'] or point!=7) for x in proof['link']['checks'])
    assert not proof['merged'] and proof['calls']==12
    assert len(fixed)==proof['total_calls']==12+extra['calls']
    records = extra.get('cases',[])
    supplied = extra.get('runs',[])
    missed = extra.get('incomplete',0)
    applied = sum(map(len,supplied))
    linked = extra.get('links',[])
    assert applied==extra['calls']+len(linked)==4*(len(records)-missed)
    assert len(linked)==extra.get('reused',0)
    if records:
        assert extra['integrity'] and extra['unchanged']
        assert len(supplied)==4 and supplied[:2]==supplied[2:]
        assert applied + extra.get('unreviewed',0)==64
    for item in linked:
        x = fixed[item['call']-len(calls)-1]
        assert x==(records[item['position']]['input_id'],bool(item['step']%2))
    fault = {records[i]['input_id'] for run in supplied for i,x in enumerate(run) if x['fault']}
    if fault:
        assert point is not None and fault=={digest({k:bool(point&(1<<i)) for i,k in enumerate('abcd')})}
    return dict(point='correct' if point is None else point,mode=mode,trace=digest(calls),
                source=proof['before'],edit=proof['after'],suite=proof['suite_id'],
                fixed=proof['fixed_status'],status=proof['status'],extra=extra['status'],
                verified=int(proof['link']['verified']),
                calls=actual,supplement=extra['calls'],linked=len(linked),expected=len(records),
                complete=len(records)-missed,missing=missed,failures=len(fault),
                stopped=int(extra.get('stop')=='confirmed_regression'),
                ms=round(ms,4),cpu_ms=round(used,4),worker_peak=peak_bytes())


def summary(rows):
    index = {(str(r['point']),r['mode']):r for r in rows}
    if len(index)!=len(rows) or len(rows)!=68:
        raise ValueError('incomplete comparisons')
    if len({x['edit'] for x in rows})!=17 or len({(x['source'],x['trace'],x['suite']) for x in rows})!=1:
        raise ValueError('baseline changed')
    groups = {}
    for point in ('correct',*map(str,range(16))):
        reference = index[point,'all']
        fixed = point in ('0','7','8')
        correct = point=='correct'
        for mode in ARMS:
            r = index[point,mode]
            v = {k:int(r[k]) for k in ('calls','supplement','linked','expected','complete',
                                       'missing','failures','stopped')}
            if (r['edit']!=reference['edit'] or r['fixed']!=reference['fixed']
                    or int(r['verified'])!=int(point!='7')
                    or r['fixed']!=('HOLD' if fixed else 'VERIFIED_CANDIDATE')
                    or r['status']!=('VERIFIED_CANDIDATE' if correct else 'HOLD')
                    or r['extra']!=('NOT_RUN' if fixed else 'VERIFIED_OBSERVATIONS' if correct else 'HOLD')):
                raise ValueError('inconsistent decision')
            if (v['expected']!=(0 if fixed else 16) or v['failures']!=int(not fixed and not correct)
                    or v['calls']!=38+v['supplement'] or v['missing']!=v['expected']-v['complete']
                    or v['supplement']+v['linked']!=4*v['complete']
                    or not 0<=v['linked']<=12 or v['linked']%4 or not 0<=v['missing']<=15
                    or v['stopped']!=int(v['missing']>0)):
                raise ValueError('invalid cost or missing scope')
            if mode in ('all','stop') and v['linked'] or mode in ('all','reuse') and v['missing']:
                raise ValueError('unrequested shortcut')
            if correct and v['missing'] or r['status']=='VERIFIED_CANDIDATE' and v['complete']!=16:
                raise ValueError('incomplete acceptance')
            if not fixed and not v['missing'] and mode in ('reuse','both') and v['linked']!=12:
                raise ValueError('missing fixed evidence')
            group = 'correct' if correct else 'suite' if fixed else 'outside'
            groups.setdefault((group,mode),[]).append(r)
    for (name,mode),data in groups.items():
        baseline = groups[name,'all']
        avg = lambda column: round(mean(float(x[column]) for x in data),4)
        base = mean(float(x['calls']) for x in baseline)
        yield dict(group=name,mode=mode,n=len(data),calls=avg('calls'),
                   reduction=round(100*(base-mean(int(x['calls']) for x in data))/base,4),
                   min_calls=min(int(x['calls']) for x in data),max_calls=max(int(x['calls']) for x in data),
                   stopped=sum(int(x['stopped']) for x in data),missing=avg('missing'),
                   linked=avg('linked'),ms=avg('ms'),cpu_ms=avg('cpu_ms'),
                   median_ms=round(median(float(x['ms']) for x in data),4),
                   peak=max(int(x['worker_peak']) for x in data))


def main(folder):
    if not __debug__:
        raise RuntimeError('assertions required')
    folder.mkdir(exist_ok=False)
    rows = []
    with TemporaryDirectory() as tmp:
        for i,point in enumerate(POINTS):
            start = i % len(ARMS)
            for m in ARMS[start:]+ARMS[:start]:
                rows.append(measure(point,m,Path(tmp)))
            save(folder/('point-'+str(point)+'.csv'),rows[-4:])
            print(point,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
