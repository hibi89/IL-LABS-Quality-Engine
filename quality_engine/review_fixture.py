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
