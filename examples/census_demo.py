"""A prepaid local screen. Only the fixture sees the failure combinations."""
from pathlib import Path
import sys

from quality_engine.campaign import Adapter, audit
from quality_engine.campaign_report import export


def request(policy='census15'):
    return dict(schema=1, run_id='options', adapter='options', revision='v1', policy=policy,
                seed=812, dimension=6, count=8, rows=[dict.fromkeys('abcdef',False) for _ in range(8)],
                clock=0, state='clean', budget=280, screen=240)


def fixture(index, values):
    enabled = ''.join(sorted(k for k,v in values.items() if v))
    if index in (1,4) and enabled in ('abc','def'):
        raise ValueError('options conflict')
    return dict(count=len(enabled))


def demo(folder):
    folder.mkdir(exist_ok=False)
    for policy in ('neighbor15','census15'):
        path = folder/policy
        calls = []
        def run(i,x):
            calls.append((i, x.copy()))
            return fixture(i,x)
        adapter = Adapter('options','v1','none',run)
        task = request(policy)
        paused = audit(task,adapter,path,stop_after=121)
        assert paused['status']=='PAUSED' and len(calls)==121
        report = audit(task,adapter,path,resume=True)
        assert report==audit(task,adapter,path,resume=True)
        assert report['costs']['calls']==len(calls)<=task['budget']
        assert report['not_run']==8*64-task['screen']
        export(path,report)
        print(policy, report['status'],len(calls),report['counts'],report['decision'])


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    demo(Path(sys.argv[1]))
