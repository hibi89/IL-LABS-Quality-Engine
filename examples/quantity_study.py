"""QE13-008. Independently generated signed integer labels for a synthetic meter."""
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean, median, stdev
import sys

from quality_engine.contracts import digest, require
from quality_engine.quantities import Scale, decimal, derive, rounded
from quality_engine.reference import Reference
from .paired import save
from .time_exchange import peak_bytes
from .window_study import timed


SEEDS = range(15700,15850)
METHODS = ('pair','raw','verified','missing','changed')
MODES = ('clean','shared')
DOCUMENT = (b'Meter check. Same units or multiply ratios by 100. Round each magnitude '
            b'half up. Hold if rounding via the displayed value changes the final '
            b'number, stored discrepancy exceeds 1e-8 final units or divisor is '
            b'zero. Missing observations are outside coverage.')
HOLD = dict(state='HOLD')
UNKNOWN = dict(state='unknown')


def digits(n,places):
    s = str(abs(n)).zfill(places+1)
    return ('-' if n<0 else '')+(s[:-places]+'.'+s[-places:] if places else s)


def number(n,places):
    return dict(state='VALUE',value=digits(n,places))


def cases(seed):
    """Return data, right answer and deliberately shared wrong answer (integer control)."""
    rng = Random(seed)
    for p,sign,extra in product(range(7),(1,-1),(0,2)):
        info = dict(approval=p,display=p+1,unit='same' if extra==0 else 'to_percent')
        for tail in (44,45,49,50,51,55,99):
            tick = 100*rng.randrange(5,100000)+tail
            data = dict(info,operation='read',stored=digits(sign*tick,p+2+extra))
            direct = (tick+50)//100
            back = ((tick+5)//10+5)//10
            actual = number(sign*direct,p)
            yield data, (HOLD if back!=direct else actual), (
                actual if back!=direct else number(sign*(direct+1),p))
        for error in (0,5,-5,10,-10,11,-11):
            base = sign*rng.randrange(5,100000)
            data = dict(info,operation='ratio',numerator=str(base),denominator=str(10**(p+extra)),
                        stored=digits(base*10**(9-p)+error,9+extra),tolerance='0.00000001')
            actual = number(base,p)
            yield data, (HOLD if abs(error)>10 else actual), (
                actual if abs(error)>10 else number(base+sign,p))
    yield dict(data,denominator='0',stored=None),HOLD,number(0,p)
    yield dict(data,stored=None),UNKNOWN,UNKNOWN


def _raw(data):
    if data['operation']=='read':
        return Scale(data['unit'],data['approval'],'raw').inspect(data['stored']).payload()
    divisor = decimal(data['denominator'])
    if not divisor:
        return HOLD
    if data['stored'] is None:
        return None
    x = decimal(data['numerator'])/divisor
    value = rounded(x*(100 if data['unit']=='to_percent' else 1),data['approval'])
    return dict(state='VALUE',value=value)


def _compare(expected,seen):
    if expected is None:
        return 'UNASSESSED'
    if expected!=seen:
        return 'FAIL'
    return 'HOLD' if expected==HOLD else 'PASS'


def _counts(labels,decisions,shared):
    counts = Counter()
    for expected,verdict in zip(labels,decisions,strict=True):
        if expected==UNKNOWN:
            counts['unknown_pass'] += int(verdict=='PASS')
            counts['unknown_kept'] += int(verdict=='UNASSESSED')
            continue
        if expected==HOLD:
            counts['hold_pass'] += int(verdict=='PASS')
            counts['hold_kept'] += int(verdict=='HOLD')
        if verdict in ('HOLD','UNASSESSED'):
            counts['held_positive' if shared else 'held_negative'] += 1
        elif verdict=='FAIL':
            counts['tp' if shared else 'fp'] += 1
        else:
            require(verdict=='PASS','invalid outcome')
            counts['fn' if shared else 'tn'] += 1
    return {k:counts[k] for k in ('tp','fp','tn','fn','held_positive','held_negative',
                                   'hold_kept','hold_pass','unknown_kept','unknown_pass')}


def measure(seed):
    data,answers,wrong = zip(*cases(seed))
    spec = dict(schema=1,id='telemetry',sources=dict(policy=sha256(DOCUMENT).hexdigest()),
                cases=[dict(index=i,input=x,rule=x['operation'],sources=['policy'])
                       for i,x in enumerate(data)])
    (manifest,scope),compile_ns,compile_cpu = timed(lambda:derive(spec))
    for row,answer in zip(manifest['cases'],answers,strict=True):
        require(row.get('expect',UNKNOWN)==answer and
                row['kind']=={'unknown':'unresolved','HOLD':'hold','VALUE':'derived'}[answer['state']],
                'integer and rational targets diverged')
    require(len(answers)==394 and answers.count(HOLD)==113 and answers.count(UNKNOWN)==1,'scope')
    require(sum(a!=b for a,b in zip(answers,wrong))==393,'bad shared control')
    tables = {}
    for key,material in (('verified',{'policy':DOCUMENT}),('missing',{}),('changed',{'policy':b'v2'})):
        tables[key] = timed(lambda:Reference(manifest,material))
    direct,raw_ns,raw_cpu = timed(lambda:[_raw(x) for x in data])
    rng = Random(seed)
    conditions = list(product(MODES,METHODS))
    rng.shuffle(conditions)
    for mode,method in conditions:
        a = answers if mode=='clean' else wrong
        b = tuple(dict(y) for y in a)
        if method=='pair':
            setup = cpu = 0
            fn = lambda:['PASS' if x==y else 'FAIL' for x,y in zip(a,b,strict=True)]
        elif method=='raw':
            setup,cpu = raw_ns,raw_cpu
            fn = lambda:[_compare(x,y) for x,y in zip(direct,a,strict=True)]
        else:
            ref,setup,cpu = tables[method]
            setup += compile_ns
            cpu += compile_cpu
            fn = lambda:[ref(i,x,a[i]).verdict for i,x in enumerate(data)]
        decisions,elapsed,used = timed(fn)
        if method=='verified':
            require(decisions==[_compare(None if e==UNKNOWN else e,y) for e,y in zip(answers,a)],
                    'reference failed integer control')
        elif method in ('missing','changed'):
            require(set(decisions)=={'HOLD' if method=='changed' else 'UNASSESSED'},'material loss')
        yield dict(seed=seed,mode=mode,method=method,points=len(a),known=393,holds=113,
                   reference=scope['manifest_id'],observations=digest([a,b]),decisions=digest(decisions),
                   **_counts(answers,decisions,mode=='shared'),setup_ns=setup,check_ns=elapsed,
                   setup_cpu=cpu,check_cpu=used,peak_bytes=peak_bytes())


def summary(rows):
    rows = list(rows)
    index = {(int(r['seed']),r['mode'],r['method']):r for r in rows}
    require(len(rows)==len(index) and set(index)==set(product(SEEDS,MODES,METHODS)),'unpaired rows')
    require(len({r['reference'] for r in rows})==len(SEEDS),'reused seed')
    for seed in SEEDS:
        require(len({index[seed,m,k]['reference'] for m,k in product(MODES,METHODS)})==1,'reference')
        for m in MODES:
            require(len({index[seed,m,k]['observations'] for k in METHODS})==1,'different observations')
        require(index[seed,'clean','pair']['observations']!=index[seed,'shared','pair']['observations'],
                'unchanged observations')
    keys = ('tp','fp','tn','fn','held_positive','held_negative','hold_kept','hold_pass',
            'unknown_kept','unknown_pass')
    for mode,method in product(MODES,METHODS):
        selected = [index[s,mode,method] for s in SEEDS]
        common = mode=='shared'
        for r in selected:
            require([int(r[k]) for k in ('points','known','holds')]==[394,393,113],'wrong scope')
            c = {k:int(r[k]) for k in keys}
            require(min(c.values())>=0 and c['tp']+c['fn']+c['held_positive']==393*common and
                    c['fp']+c['tn']+c['held_negative']==393*(not common) and
                    c['hold_kept']+c['hold_pass']<=113 and c['unknown_kept']+c['unknown_pass']<=1,
                    'inconsistent counts')
            if method=='verified':
                require(c['tp']==393*common and c['tn']==280*(not common) and
                        c['hold_kept']==113*(not common) and c['unknown_kept']==1 and
                        c['fp']==c['fn']==c['hold_pass']==0,'incorrect decision')
            if method in ('missing','changed'):
                require(c['held_positive']+c['held_negative']==393 and
                        c['unknown_kept']==int(method=='missing'),'material check')
            require(int(r['check_ns'])>0 and int(r['peak_bytes'])>0 and
                    all(int(r[k])>=0 for k in ('setup_ns','check_cpu','setup_cpu')),'timing')
        require(len({r['decisions'] for r in selected})==1,'unstable statuses')
        metric = 'tp' if common else 'fp'
        diff = [(int(r[metric])-int(index[s,mode,'raw'][metric]))/393
                for r,s in zip(selected,SEEDS)]
        counts = {k:sum(int(r[k]) for r in selected) for k in keys}
        yield dict(mode=mode,method=method,seeds=len(SEEDS),known=len(SEEDS)*393,**counts,
                   metric=metric,vs_raw=round(mean(diff),7),half95=round(1.96*stdev(diff)/len(diff)**.5,7),
                   setup_ms=round(median(int(r['setup_ns']) for r in selected)/1e6,5),
                   check_ms=round(median(int(r['check_ns']) for r in selected)/1e6,5),
                   avg_cpu_ms=round(mean(int(r['check_cpu'])+int(r['setup_cpu']) for r in selected)/1e6,5),
                   peak_bytes=max(int(r['peak_bytes']) for r in selected))


def run(root):
    root.mkdir(exist_ok=False)
    rows = []
    for i,seed in enumerate(SEEDS,1):
        rows.extend(measure(seed))
        if i%10==0:
            print(i,len(rows),flush=True)
    save(root/'pairs.csv',rows)
    save(root/'summary.csv',summary(rows))


if __name__=='__main__':
    run(Path(sys.argv[1]))
