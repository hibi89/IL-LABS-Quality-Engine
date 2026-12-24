"""Versioned aggregate-only experience, with explicit family exclusion and rollback."""
from collections import Counter
from math import isclose
from pathlib import Path
import re

from .adaptive import adaptive, _patterns
from .allocation import allocate
from .contracts import digest, keys, number, pretty, read, require
from .selective import fingerprint
from .transfer import STRATEGIES, prior


def _version(x):
    require(type(x) is int and x==1,'invalid experience schema')


def _token(x):
    require(type(x) is str and re.fullmatch('[0-9a-f]{64}',x),'invalid digest')


def _check(record):
    keys(record,('version','family','source','generation','shape','dimension','outcomes',
                 'graph','arms','events'))
    require(type(record['version']) is int and record['version'] in (1,2),'invalid profile schema')
    _token(record['family'])
    _token(record['source'])
    require(type(record['generation']) is int and 0<=record['generation']<=10**8,'bad generation')
    require(type(record['dimension']) is int and 2<=record['dimension']<=8,'bad dimension')
    shape = record['shape']
    require(type(shape) is list and len(shape)==5 and
            isclose(sum(number(x,0,1) for x in shape),1),'bad input mix')
    for name,size in [('outcomes',4),('graph',3)]:
        v = record[name]
        require(type(v) is list and len(v)==size and all(type(x) is int and 0<=x<=10**7 for x in v),
                'bad aggregate')
    keys(record['arms'],STRATEGIES)
    total = 0
    for item in record['arms'].values():
        require(type(item) is list and len(item)==3,'bad strategy stats')
        n,reward,cost = item
        require(type(n) is int and 0<=n<=8192,'bad count')
        number(reward,0,n)
        number(cost,n*1e-9,n*1e9)
        total += n
    require(0<total==sum(record['outcomes'])<=8192,'inconsistent outcomes')
    events = record['events']
    require(type(events) is list and len(events)<=1024,'invalid event history')
    state = 'active'
    for event in events:
        require(type(event) is list and len(event)==2,'invalid event')
        action,delta = event
        number(delta,-1,1)
        if action=='compare':
            require(state=='active','profile unavailable')
            if delta<0:
                state='quarantined'
        elif action=='discard':
            require(state!='discarded' and delta==0,'already discarded')
            state='discarded'
        elif action=='restore':
            require(state!='active' and delta>=0,'manual recovery requires non-negative control')
            state='active'
        else:
            raise ValueError('invalid transition')
    return state


def remember(family, revision, generation, designs, trace, costs, graph=None, *, summaries=None):
    """Only numeric distributions survive. Family must be the stable lineage root."""
    require(type(family) is str and family and type(revision) is str and revision,'missing identity')
    require(designs and len(trace)==len(costs),'missing history')
    d = len(designs[0]['changes'])
    require(all(len(b['changes'])==d for b in designs),'mixed dimension')
    counts = Counter()
    rewards = Counter()
    units = Counter()
    outcomes = [0]*4
    seen = set()
    errors = set()
    covered = Counter()
    categories = set()
    if summaries is not None:
        require(len(summaries)==len(trace) and 2<=d<=8,'signature count or dimension mismatch')
    for position, ((j,m,arm,status,flags),cost) in enumerate(zip(trace,costs)):
        require(type(j) is int and 0<=j<len(designs) and type(m) is int and 0<=m<1<<d
                and (j,m) not in seen,'invalid trace')
        seen.add((j,m))
        number(cost,1e-9,1e9)
        if summaries is not None:
            # Include control calls in coverage but never credit an arm for them.
            gains = []
            for width in (3,4):
                pattern = _patterns(d,width)[m]
                gains.append((pattern & ~covered[j,width]).bit_count()/pattern.bit_count())
                covered[j,width] |= pattern
            category = (j,digest(summaries[position]))
            novel = status=='ok' and category not in categories
            if status=='ok':
                categories.add(category)
        if arm in ('reduce','control'):
            continue
        require(arm in STRATEGIES and (status in ('ok','unstable','rejected') or
                status.startswith('error:')),'unsupported observation')
        bucket = {'ok':0,'rejected':1,'unstable':2}.get(status,3)
        outcomes[bucket] += 1
        counts[arm] += 1
        units[arm] += cost
        # Alerts are excluded. Execution errors are only discovery proxies.
        if summaries is None:
            rewards[arm] += .25*(status=='ok') + .75*(bucket==3 and (j,status) not in errors)
        else:
            rewards[arm] += .35*sum(gains) + .30*novel
        if bucket==3:
            errors.add((j,status))
    record = dict(version=1 if summaries is None else 2,family=digest(family),source=digest([family,revision]),
                  generation=generation,shape=fingerprint(designs),dimension=d,outcomes=outcomes,
                  graph=[len(graph[k]) for k in ('nodes','edges','unknown')] if graph else [0,0,0],
                  arms={k:[counts[k],rewards[k],units[k]] for k in STRATEGIES},events=[])
    _check(record)
    return record


def transition(record, action, delta):
    """delta is measured paired utility minus cold utility, never a target label."""
    _check(record)
    result = dict(record,events=record['events']+[[action,delta]])
    _check(result)
    return result


def select(records, family, generation, designs, *, half_life=4):
    require(type(family) is str and family and type(generation) is int and generation>=0,
            'invalid target')
    number(half_life,1,10000)
    shape = fingerprint(designs)
    d = len(designs[0]['changes'])
    active = {}
    versions = set()
    for r in records:
        state = _check(r)
        if r['family']==digest(family) or r['dimension']!=d or r['generation']>generation:
            continue
        key = r['family']
        if (key,r['generation']) in versions:
            raise ValueError('ambiguous version')
        versions.add((key,r['generation']))
        if key not in active or r['generation']>active[key][0]['generation']:
            active[key] = r,state
    weights, sources = Counter(),[]
    for r,state in active.values():
        if state!='active':
            continue
        similarity = sum(min(a,b) for a,b in zip(shape,r['shape']))
        if similarity<=0:
            continue
        age = generation-r['generation']
        decay = 2**(-age/half_life)
        if decay<1/256:
            continue
        baseline = sum(c for n,v,c in r['arms'].values())/sum(r['outcomes'])
        stats = {k:[n,v*min(1,baseline*n/c) if c else 0] for k,(n,v,c) in r['arms'].items()}
        bias = prior([[dict(version=1,dimension=d,stats=stats)]],d)
        trust = sum(r['outcomes'])/(sum(r['outcomes'])+32)
        for k,value in bias.items():
            weights[k] += value*similarity*decay*trust
        sources.append(dict(schema=r['version'],family=r['family'],revision=r['source'],age=age,
                            decay=decay,similarity=similarity,confidence=trust))
    return dict(sources=sources,bias={k:v/len(sources) for k,v in weights.items()})


def transfer_window(run, rows, records, family, generation, *, count=10, dimension=6,
                    seed=0, budget=None):
    records = tuple(records)
    for record in records:
        _check(record)
    def policy(observe,designs,d,limit,key):
        selected = select(records,family,generation,designs)
        n = len(designs)
        if limit is None:
            limit = min(8192,n*min(1<<d,2+d+d*(d-1)//2))
        result = allocate(observe,n,d,limit,key,bias=selected['bias'])
        result['transfer'] = selected
        return result
    return adaptive(run,rows,count,dimension,seed,budget,_policy=policy)


def save(path, records):
    records = list(records)
    for record in records:
        _check(record)
    payload = pretty(dict(version=1,records=records,checksum=digest(records)))
    require(len(payload.encode())<=16_000_000,'snapshot too large')
    with Path(path).open('x',encoding='utf8',newline='\n') as stream:
        stream.write(payload)


def load(path):
    bundle = read(path)
    keys(bundle,('version','records','checksum'))
    _version(bundle['version'])
    require(type(bundle['records']) is list and bundle['checksum']==digest(bundle['records']),
            'damaged snapshot')
    for r in bundle['records']:
        _check(r)
    return bundle['records']
