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


def period_example(name,seed,policy,budget):
    from dataclasses import replace
    from .advisory import from_periods
    from .drift import Panel
    from .recurrence import prepare

    def panel(t,regime):
        def label(i):
            if regime=='novel':
                return bool((i//2)%2)
            return bool(i%2)!=(regime=='reverse')
        return Panel(t,[dict(id=f'panel{t}.{i}',score=.85 if i%2 else .15,
                             label=label(i)) for i in range(240)])

    def run(i,x):
        return dict(value=int(x['b'] if name=='review-novel' else x['a']),
                    risk=.15 if x['a'] else .85)

    archive = prepare([(panel(0,'reverse'),panel(1,'reverse')),
                       (panel(2,'stable'),panel(3,'stable'))],bins=2,minimum=20)
    variant = {'review-return':'reverse','review-after':'stable','review-novel':'novel'}[name]
    study = from_periods('periods-v1',lambda y:y['risk'],archive,panel(4,variant),
                         as_of=5,max_age=6)
    request,adapter = example(seed,policy,budget)
    request.update(run_id=name,clock=5,adapter=name,revision='sensor-v3')
    return request,replace(adapter,name=name,version='sensor-v3',run=run,review=study)


def local_example(name,seed,policy,budget):
    from dataclasses import replace
    from .advisory import from_local
    from .drift import Panel
    from .recurrence import prepare

    def truth(t,index,third):
        if t<4:
            return (index>=2)!=(t<2)
        if name=='review-partial' and index==2:
            return third
        return bool(index%2)!=(name=='review-delayed' and t==6)

    def panel(t,n):
        return Panel(t,[dict(id=f'local{t}.{i}',score=(i%4+.5)/4,
                             label=truth(t,i%4,bool(i//4%2))) for i in range(n)])

    def run(i,x):
        index = int(x['a'])+2*int(x['b'])
        return dict(value=int(truth(6,index,x['c'])),risk=(index+.5)/4)

    archive = prepare([(panel(0,480),panel(1,480)),(panel(2,480),panel(3,480))],bins=4)
    study = from_local('local-v1',lambda y:y['risk'],archive,panel(4,240),panel(5,1200),as_of=6)
    request,adapter = example(seed,policy,budget)
    request.update(run_id=name,clock=6,adapter=name,revision='sensor-v4')
    return request,replace(adapter,name=name,version='sensor-v4',run=run,review=study)


def current_example(name,seed,policy,budget):
    from dataclasses import replace
    from .advisory import from_current
    from .current import Sample,Scope
    from .drift import Panel
    from .recurrence import prepare

    def panel(t,n,reverse=False):
        return Panel(t,[dict(id=f'rev{t}.{i}',score=.85 if i%2 else .15,
                             label=bool(i%2)!=reverse) for i in range(n)])

    def run(i,x):
        return dict(value=int(x['a']),risk=.15 if x['a'] else .85)

    def scope(revision):
        return Scope.capture(release=revision,inputs=b'bits',contract=b'zero-v1',sensor=b'risk-v1')

    archive = prepare([(panel(0,480,True),panel(1,480,True)),(panel(2,480),panel(3,480))],bins=2)
    old = scope(b'prior')
    current = old if name in ('review-unmarked','review-monitor','review-resampled') else scope(b'changed')
    args = 'current-v1',lambda y:y['risk'],archive
    study = from_current(*args,Sample(panel(4,240),old),Sample(panel(5,1200),old),
                         as_of=6,scope=lambda:current)
    if name in ('review-monitor','review-resampled'):
        from .advisory import check_current,renew_current
        sample = Panel(6,[dict(r,id='alarm.'+r['id']) for r in panel(6,120,True).rows])
        study = check_current(study,Sample(sample,current),size=120)
        if name=='review-resampled':
            study = renew_current(study,archive,Sample(panel(6,240,True),current),
                                  Sample(panel(7,1200,True),current),as_of=8)
    if name=='review-renewed':
        study = from_current(*args,Sample(panel(6,240,True),current),Sample(panel(7,1200,True),current),
                             as_of=8,scope=lambda:current,previous=study)
    request,adapter = example(seed,policy,budget)
    request.update(run_id=name,clock=study.history.as_of,adapter=name,revision='sensor-v5')
    return request,replace(adapter,name=name,version='sensor-v5',run=run,review=study)
