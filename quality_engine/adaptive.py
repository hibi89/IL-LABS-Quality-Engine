"""Feedback-driven scheduling. The scheduler sees only completed calls."""
from collections import Counter, deque
from functools import lru_cache
from itertools import combinations
from math import log, sqrt

from .contracts import canonical
from .explore import _categorical
from .interactions import blocks, invoke, order, point, subsets, witnesses
from .logic import LogicModel

ARMS = ('layered','pairwise','rotation','unrotated')


@lru_cache(maxsize=1024)
def _orders(d,seed):
    return {a:tuple(order(d,a,seed,1<<d)) for a in ARMS}


@lru_cache(maxsize=8)
def _patterns(d,width=3):
    # One bit per assignment to a triple (a pair for two dimensions).
    t=min(d,width)
    axes=list(combinations(range(d),t))
    return tuple(sum(1<<((i<<t)+sum(((m>>j)&1)<<b for b,j in enumerate(js)))
                     for i,js in enumerate(axes)) for m in range(1<<d))


def signature(output):
    # Avoid raw texts, collections and opaque identifiers dominating the reward.
    return tuple(sorted((k,v) for k,v in output.items() if _categorical(v)))


def _ucb(reward, count, step):
    return reward/count + .65*sqrt(log(step+2)/count) if count else 10.


class _Pool:
    def __init__(self,d,seed):
        self.order={a:deque(o) for a,o in _orders(d,seed).items()}
        self.seen={}
        self.covered=0
        self.four=0
        self.other=_patterns(d,4)
        self.reductions=0
        self.reward=0.
        self.fresh=set()
        self.alerts=set()
        self.queue=deque()
        self.queued=set()

    def next(self,patterns,counts,rewards,step,bias=None):
        while self.queue and self.reductions<len(self.seen)//16:
            m=self.queue.popleft()
            if m not in self.seen:
                self.reductions+=1
                return 'reduce',m
        options=[]
        def gain(m):
            return ((patterns[m]&~self.covered).bit_count()/patterns[m].bit_count()+
                    (self.other[m]&~self.four).bit_count()/self.other[m].bit_count())
        def score(arm,m):
            bonus=(bias or {}).get(arm,0.)/(1+counts[arm]/12)
            return _ucb(rewards[arm],counts[arm],step)+1.25*gain(m)+bonus
        for arm,q in self.order.items():
            while q and q[0] in self.seen:
                q.popleft()
            m=q[0]
            value=score(arm,m)
            options.append((value,-counts[arm],arm,m))
        # Explicitly target holes left by all prior strategy proposals.
        arm='holes'
        m=max((v for v in self.order['rotation'] if v not in self.seen),key=gain)
        options.append((score(arm,m),-counts[arm],arm,m))
        _,_,a,m=max(options)
        return a,m

    def update(self,m,status,signals,summary,pattern):
        gain=(pattern&~self.covered).bit_count()/pattern.bit_count()
        self.covered|=pattern
        self.four|=self.other[m]
        new=set(signals)-self.alerts
        novelty=status=='ok' and summary not in self.fresh
        self.seen[m]=(status,tuple(sorted(signals)))
        self.alerts.update(new)
        if status=='ok':
            self.fresh.add(summary)
        if signals:
            for j in subsets(m):
                if j not in self.seen and j not in self.queued:
                    self.queue.append(j)
                    self.queued.add(j)
        value=.4*gain+.3*novelty+.3*bool(new)
        self.reward+=value
        return value


def schedule(observe,n,d,budget=None,seed=0,*,bias=None,_prefix=()):
    """observe(block, mask) -> status, iterable of signals, hashable output signature."""
    if type(d) is not int or not 2<=d<=8 or type(n) is not int or not 1<=n<=500:
        raise ValueError('invalid design')
    if budget is None:
        budget=min(8192,n*min(1<<d,2+d+d*(d-1)//2))
    if type(budget) is not int or not 1<=budget<=min(n*(1<<d),8192):
        raise ValueError('invalid screening budget')
    patterns=_patterns(d)
    pools=[_Pool(d,seed+j) for j in range(n)]
    counts,rewards=Counter(),Counter()
    trace=[]
    screening=n*min(1<<d,2+d+d*(d-1)//2)
    controls=[0]+[1<<i for i in range(d)]+[(1<<i)|(1<<j) for i,j in combinations(range(d),2)]
    for step in range(budget):
        # Balance block exploration with evidence yield, never starve untested blocks.
        def priority(j):
            p=pools[j]
            score=_ucb(p.reward,len(p.seen),step)-.10*bool(p.alerts)
            if step>=screening:
                # Fill missing lower-order controls before spending spare calls.
                if p.queue and p.reductions<d+2:
                    score+=3.
                elif not all(m in p.seen for m in controls):
                    score+=1.
            return score
        if step < len(_prefix):
            idx,m,arm = _prefix[step]
            p = pools[idx]
        else:
            idx=max((j for j,p in enumerate(pools) if len(p.seen)<1<<d),key=priority)
            p=pools[idx]
            arm=None
            if step>=screening:
                while p.queue and p.reductions<d+2:
                    m=p.queue.popleft()
                    if m not in p.seen:
                        arm='reduce'
                        p.reductions+=1
                        break
                if not arm:
                    m=next((v for v in controls if v not in p.seen),None)
                    if m is not None:
                        arm='control'
            if not arm:
                arm,m=p.next(patterns,counts,rewards,step,bias)
        status,signals,summary=observe(idx,m)
        signals=tuple(signals)
        value=p.update(m,status,signals,summary,patterns[m])
        counts[arm]+=1
        rewards[arm]+=value
        trace.append((idx,m,arm,status,signals))
    hits=[]
    for j,p in enumerate(pools):
        for m,(status,flags) in p.seen.items():
            for signal in flags:
                lower=[p.seen.get(s) for s in subsets(m) if s!=m]
                if any(x and signal in x[1] for x in lower):
                    continue
                hits.append(dict(block=j,mask=m,signal=signal,
                                 complete=all(x and x[0]=='ok' for x in lower)))
    return dict(allocation=dict(counts),per_block=[len(p.seen) for p in pools],
                trace=trace,hits=hits,budget=budget)


def adaptive(run,rows,count=10,dimension=6,seed=0,budget=None,*,bias=None,_policy=None):
    """budget includes baseline learning, screening and subset checks."""
    designs=list(blocks(rows,count,dimension,seed))
    if not designs:
        raise ValueError('no eligible blocks')
    cap=min(8192,len(designs)*(1<<dimension))
    if budget is not None and (type(budget) is not int or not len(rows)<budget<=len(rows)+cap):
        raise ValueError('budget must cover training and at least one trial within the design')
    base=[invoke(run,i,x) for i,x in enumerate(rows)]
    if any(s!='ok' for s,_ in base):
        raise ValueError('baseline failed; review fixtures before exploration')
    model=LogicModel(list({canonical(y):y for s,y in base}.values()))
    prior=[set(model.inspect(y)['alerts']) for _,y in base]
    cache=[dict(status={},values={}) for _ in designs]
    def observe(j,m):
        spec=designs[j]
        i=spec['index']
        status,y=invoke(run,i,point(rows[i],spec['changes'],m))
        if m==0 and (status!='ok' or canonical(y)!=canonical(base[i][1])):
            status='unstable'
        alerts=(set(model.inspect(y)['alerts'])-prior[i] if status=='ok'
                else ({status} if status!='rejected' else set()))
        cache[j]['status'][m]=status
        cache[j]['values'][m]=y
        return status,sorted(alerts),signature(y)
    limit = None if budget is None else budget-len(rows)
    if _policy is None:
        result=schedule(observe,len(designs),dimension,limit,seed,bias=bias)
    else:
        result=_policy(observe,designs,dimension,limit,seed)
    for spec,data in zip(designs,cache):
        spec['axes']=list(spec['changes'])
        full=[m for m in data['status'] if all(s in data['status'] for s in subsets(m))]
        spec['interactions']=witnesses(data,full)
    result.update(designs=designs,calls=len(rows)+result['budget'],training=len(rows),
                  scope='local_advisory')
    return result
