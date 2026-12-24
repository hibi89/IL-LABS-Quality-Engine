"""Synthetic sensor, two separate historical panels and a held-out contract."""
from .campaign import Adapter
from .advisory import from_history


def example(seed,policy,budget):
    def history(prefix):
        return [dict(id=prefix+str(i),score=.85 if i%2 else .15,label=bool(i%2))
                for i in range(240)]
    def run(i,x):
        return dict(value=int(x['a']),risk=.85 if x['a'] else .15)
    def correct(i,x,y):
        return y['value']==0
    def read_score(y):
        return y['risk']
    study = from_history('sensor-v1',read_score,history('learning'),history('control'),
                         bins=2,minimum=20)
    adapter = Adapter('review-study','sensor-v1','zero-v1',run,correct,review=study)
    spec = dict(schema=1,run_id='review-demo',adapter=adapter.name,revision='sensor-v1',
                seed=seed,policy=policy,dimension=6,count=1,rows=[dict.fromkeys('abcdef',False)],
                clock=0,state='empty',budget=budget,screen=64)
    return spec,adapter

def window_example(name,seed,policy,budget):
    from dataclasses import replace
    from .advisory import from_windows
    from .drift import Panel

    def panel(epoch,inverted=False):
        return Panel(epoch,[dict(id=f'w{epoch}.{i}',score=.85 if i%2 else .15,
                                 label=bool(i%2)!=inverted) for i in range(240)])

    def run(i,x):
        return dict(value=int(x['a']),risk=.15 if x['a'] else .85)

    request,adapter = example(seed,policy,budget)
    recent = name!='review-late'
    clock = 8 if name=='review-expired' else 4
    study = from_windows('windows-v1',lambda y:y['risk'],panel(1),panel(2,recent),
                         panel(3,recent),as_of=clock,max_age=2,bins=2,minimum=20)
    request.update(run_id=name,clock=clock,adapter=name,revision='sensor-v2')
    return request,replace(adapter,name=name,version='sensor-v2',run=run,review=study)
