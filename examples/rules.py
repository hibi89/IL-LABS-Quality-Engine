"""Reproduce one or both synthetic predicates using real journaled campaigns."""
from pathlib import Path
from statistics import mean,stdev
import sys
from tempfile import TemporaryDirectory

from quality_engine.campaign import Adapter,Violations,audit
from quality_engine.local_demo import request
from quality_engine.contracts import digest
from examples.paired import save


def fixture(seed,mode='both',budget=48):
    seen = []
    def run(i,x):
        seen.append(x)
        return dict(first=x['a'] and x['b'],second=x['c'])
    def judge(i,x,y):
        if mode=='boolean':
            return not any(y.values())
        if mode=='one':
            return not y['first']
        violations = [k for k,v in [('AB',y['first']),('C',y['second'])] if v]
        return Violations(*violations) if violations else True
    adapter = Adapter('indicators','sample1',mode,run,judge,
                      reproduce_limit=2 if mode=='both' else 1)
    spec = request(seed=seed,budget=budget,policy='hull15') | dict(
        run_id='rule-comparison',adapter='indicators',screen=16,count=1,
        rows=[dict.fromkeys('abcd',False)])
    return spec,adapter,seen


def execute(seed,root,mode):
    spec,a,calls = fixture(seed,mode)
    r = audit(spec,a,root)
    assert r['status']=='HOLD' and len(calls)==r['costs']['calls']<=48
    assert r['not_run']==0
    found = [r['minimum']]+r['additional_minima']
    assert all(m['reason']=='reproduced' and m['minimality']=='smallest_within_changes' for m in found)
    changes = [m['changes'] for m in found]
    ab,c = ['a','b'] in changes,['c'] in changes
    both = next(row for row in calls[1:17] if row['a'] and row['b'] or row['c'])
    joint = both['a'] and both['b'] and both['c']
    if mode=='both':
        assert {m['rule_id']:m['changes'] for m in found}=={'AB':['a','b'],'C':['c']}
    if mode=='one':
        assert ab
    return dict(seed=seed,method=mode,order=digest(calls[:17]),calls=len(calls),
                joint=int(joint),ab=int(ab),c=int(c),missed_ab=int(joint and not ab),
                confirmed=int(ab)+int(c))


def main(path):
    path.mkdir(exist_ok=False)
    rows = []
    modes = ('boolean','one','both')
    with TemporaryDirectory() as folder:
        for j in range(150):
            for name in modes:
                rows.append(execute(14000+j,Path(folder)/(str(j)+name),name))
            assert len({r['order'] for r in rows[-3:]})==1
            if j%25==24:
                print(j+1,flush=True)
    save(path/'pairs.csv',rows)
    groups = []
    old = [r for r in rows if r['method']=='boolean']
    for m in modes:
        data = [r for r in rows if r['method']==m]
        diff = [x['calls']-y['calls'] for x,y in zip(data,old)]
        groups.append(dict(method=m,n=len(data),mean_calls=round(mean(x['calls'] for x in data),4),
                           max_calls=max(x['calls'] for x in data),delta=round(mean(diff),4),
                           half95=round(1.96*stdev(diff)/len(diff)**.5,4),
                           **{k:sum(r[k] for r in data) for k in ('ab','c','joint','missed_ab','confirmed')}))
    save(path/'summary.csv',groups)


if __name__=='__main__':
    main(Path(sys.argv[1]))
