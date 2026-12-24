"""Exhaust every single-output regression of the synthetic four-field application."""
from collections import Counter
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
import sys

from quality_engine.campaign import audit
from quality_engine.campaign_report import export
from quality_engine.contracts import digest
from quality_engine.local_demo import quota_candidate, request
from quality_engine.receipt import verify_run
from .paired import save


def measure(flip, mode):
    spec = request(budget=112) | dict(count=1,rows=[dict.fromkeys('abcd',False)],screen=16)
    a = quota_candidate(flip,recheck=mode=='all')
    originals = []
    def log(i,row):
        originals.append(row)
        return a.run(i,row)
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'evidence'
        start,cpu = perf_counter(),process_time()
        report = audit(spec,replace(a,run=log),path)
        wall,cpu = perf_counter()-start,process_time()-cpu
        export(path,report)
        receipt = verify_run(path)
        assert receipt['state']=='HOLD' and receipt['calls']==report['costs']['calls']<=112
        proof = report['repair']
        extra = proof.get('recheck',{})
        keys = [x['input_id'] for x in extra.get('cases',[])]
        issues = {keys[i] for run in extra.get('runs',[]) for i,item in enumerate(run) if item['fault']}
        if issues:
            assert flip is not None and issues=={digest({k:bool(flip&(1<<i)) for i,k in enumerate('abcd')})}
        assert proof['unchanged'] and proof['integrity'] and not proof['merged']
        assert receipt['calls']==len(originals)+proof['calls']+extra.get('calls',0)
        return dict(point='correct' if flip is None else str(flip),method=mode,
                    source=proof['before'],change=proof['after'],suite=proof['suite_id'],
                    trace=digest(originals),fixed=proof.get('fixed_status',proof['status']),
                    extra=extra.get('status','OFF'),status=proof['status'],calls=receipt['calls'],
                    checked=len(keys),faults=len(issues),supplement=extra.get('calls',0),
                    ms=round(1000*wall,4),cpu_ms=round(1000*cpu,4))


def summary(rows):
    pairs = {(r['point'],r['method']):r for r in rows}
    if len(rows)!=len(pairs) or len(rows)!=34:
        raise ValueError('incomplete comparison')
    counts = Counter()
    sources = set()
    for p in ['correct']+[str(k) for k in range(16)]:
        a,b = [pairs[p,m] for m in ('fixed','all')]
        if any(a[k]!=b[k] for k in ('source','change','suite','trace','fixed')):
            raise ValueError('different pair')
        sources.add(a['change'])
        fixed = p in ('0','7','8')
        expect = 'HOLD' if fixed else 'VERIFIED_CANDIDATE'
        if a['status']!=a['fixed'] or a['fixed']!=expect or int(a['calls'])!=38:
            raise ValueError('fixed comparison differs')
        if b['status']!=('VERIFIED_CANDIDATE' if p=='correct' else 'HOLD'):
            raise ValueError('bad repair outcome')
        if int(b['faults'])!=int(p!='correct' and not fixed):
            raise ValueError('wrong new failure count')
        if (int(b['supplement'])!=(0 if fixed else 64) or int(b['checked'])!=(0 if fixed else 16)
                or int(b['calls'])!=38+int(b['supplement'])):
            raise ValueError('wrong cost')
        for t in (a,b):
            group = 'correct' if p=='correct' else ('suite' if fixed else 'outside')
            counts[t['method'],group,t['status'],int(t['calls'])] += 1
    if len(sources)!=17 or any(len({r[k] for r in rows})!=1 for k in ('source','suite','trace')):
        raise ValueError('fixture changed')
    for (method,location,status,calls),n in sorted(counts.items()):
        yield dict(method=method,location=location,status=status,calls=calls,n=n)


def main(folder):
    if not __debug__:
        raise RuntimeError('assertions required')
    folder.mkdir(exist_ok=False)
    rows = []
    for i,p in enumerate([None,*range(16)]):
        for m in (('fixed','all') if i%2==0 else ('all','fixed')):
            row = measure(p,m)
            save(folder/(row['point']+'-'+m+'.csv'),[row])
            rows.append(row)
        print(i,rows[-1]['point'],flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
