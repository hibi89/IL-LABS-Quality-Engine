"""Deterministic negative controls. No labels or histories go into the scheduler."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from random import Random
from statistics import mean,stdev
import sys
from time import perf_counter,process_time

from quality_engine.campaign import Adapter,_execute,plan
from quality_engine.contracts import digest
from .equivalent import fixture,SIZES
from .silent import Meter
from .paired import save


REPS = range(1950,2100)
GROUPS = ('point','declared','inferred')


def study(rep,arm,n,tight,reuse):
    req,adapter = fixture(rep,'one',arm if arm!='point' else 'legacy',n)
    if arm=='point':
        # A monotone positive condition over 1..6 coordinates, external specification.
        fields = Random(807001+rep).sample('abcdef',1+rep%6)
        def run(i,x):
            return {'valid':not all(x[k] for k in fields)}
        adapter = Adapter('paired','example1','valid1',run,lambda i,x,y:y['valid'])
    if tight:
        if arm=='point':
            req['budget'] = n+4
        else:
            req['budget'] = n+10
            adapter = replace(adapter,pairs=replace(adapter.pairs,reserve=6))
    adapter = replace(adapter,reuse_controls=reuse)
    meter = Meter()
    spec,designs = plan(req,adapter)
    t,c = perf_counter(),process_time()
    result = _execute(adapter,spec,designs,meter)
    wall,cpu = perf_counter()-t,process_time()-c
    minimum = (result['minimum'] if arm=='point' else result['pairs']['reproduction']) or {}
    links = minimum.get('reused',[])
    saved = sum(len(row['evidence']['inputs']) for row in links)
    calls = meter.index-n-1
    assert meter.index<=spec['budget'] and minimum.get('calls',0)==calls
    lookup = {(x['index'],x['input_id']):x for x in result['cases']}
    for link in links:
        proof = link['evidence']
        items = [lookup[proof['index'],k] for k in proof['inputs']]
        assert [x['observation_id'] for x in items]==proof['observations']
        assert all(x['status']=='ok' for x in items)
        assert len(items)==(1 if arm=='point' else 2)
        if arm=='point':
            assert items[0]['verdict']=='PASS'
        else:
            assert items[0]['observation_id']==items[1]['observation_id']
    case = [minimum.get(k) for k in ('case','counterpart','reason','minimality')]
    return dict(order=digest(result['cases']),case=digest(case),total=meter.index,
                paid=calls,saved=saved,hit=int(bool(minimum)),
                minimal=int(minimum.get('minimality')=='smallest_within_changes'),
                confirmed=int(minimum.get('reason')=='reproduced'),
                ms=round(wall*1000,4),cpu=round(cpu*1000,4))


def one(rep):
    out = []
    for arm in GROUPS:
        for n in SIZES:
            for tight in (0,1):
                a,b = [study(rep,arm,n,tight,mode) for mode in (False,True)]
                assert a['order']==b['order'] and a['hit']==b['hit']
                if not tight:
                    assert a['case']==b['case'] and a['paid']==b['paid']+b['saved']
                out.append(dict(rep=rep,arm=arm,n=n,tight=tight,order=a['order'],hit=a['hit'],
                                **{side+'_'+k:v for side,row in [('old',a),('new',b)]
                                   for k,v in row.items() if k not in ('order','hit')}))
    return out


def summary(rows):
    groups = {(int(r['rep']),r['arm'],int(r['n']),int(r['tight'])):r for r in rows}
    assert len(rows)==len(groups)==len(REPS)*len(SIZES)*len(GROUPS)*2
    for arm in GROUPS:
        for n in SIZES:
            for tight in (0,1):
                data = [groups[i,arm,n,tight] for i in REPS]
                diff = []
                for r in data:
                    for side in ('old_','new_'):
                        assert int(r[side+'total'])==n+1+int(r[side+'paid'])
                        assert 0<=int(r[side+'minimal'])<=int(r[side+'confirmed'])<=int(r['hit'])<=1
                    diff.append(int(r['new_paid'])-int(r['old_paid']))
                    if not tight:
                        assert r['new_case']==r['old_case'] and diff[-1]==-int(r['new_saved'])
                def total(key):
                    return sum(int(x[key]) for x in data)
                def pct(key):
                    old = total('old_'+key)
                    return round(100*(old-total('new_'+key))/old,3) if old else None
                yield dict(arm=arm,screen=n,tight=tight,n=len(data),hit=total('hit'),
                           reduction=pct('paid'),overall=pct('total'),delta=round(mean(diff),4),
                           half95=round(1.96*stdev(diff)/len(data)**.5,4),
                           **{side+k:total(side+k) for side in ('old_','new_')
                              for k in ('confirmed','minimal','paid','total','saved')},
                           **{side+k:round(mean(float(r[side+k]) for r in data),4)
                              for side in ('old_','new_') for k in ('ms','cpu')})


def main(folder):
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(2) as pool:
        for i,chunk in enumerate(pool.map(one,REPS),1):
            rows.extend(chunk)
            if i%25==0:
                print(i,len(rows),flush=True)
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
