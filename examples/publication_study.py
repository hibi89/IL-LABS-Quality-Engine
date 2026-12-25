"""Compare what a receipt, totals, current rows or an entire projection can establish."""
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from random import Random
from secrets import token_hex
from statistics import mean,median,stdev
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns,process_time_ns

from quality_engine.contracts import canonical,digest,pretty,read,require
from quality_engine.publication import Publication
from .paired import save
from .time_exchange import peak_bytes
from .window_study import timed


REPS = range(18800,18950)
CLEAN = ('normal','before','after')
FAULTS = ('latest','quantity','approval','history','drop','early')
MODES = CLEAN+FAULTS
METHODS = ('receipt','totals','current','complete')


def states(seed):
    rng = Random(197000+seed)
    n = rng.randint(8,24)
    values = rng.sample(range(1,10_000),n)
    rows = [dict(key=['unit',j],values=dict(quantity=q,approval=bool(j%2),
                                          history=[q-1,q])) for j,q in enumerate(values)]
    old = dict(point=digest(['start',seed]),meta=dict(batch=1),complete=True,rows=rows)
    live = deepcopy(old)
    a,b = [r['values'] for r in live['rows'][:2]]
    a['quantity'],b['quantity'] = b['quantity'],a['quantity']
    for record in (a,b):
        record['history'].append(record['quantity'])
    live.update(point=digest(['now',seed]))
    return live,old


def contract(seed,mode):
    require(mode in MODES,'unrecognized worker')
    source,snapshot = states(seed)
    boundary = 'before' if mode in ('before','early') else 'after' if mode=='after' else 'normal'
    return dict(schema=1,id='publication',boundary=boundary,backup=sha256(canonical(snapshot)).hexdigest(),
                source=source,copy=snapshot)


def totals(view):
    return (len(view['rows']),sum(x['values']['quantity'] for x in view['rows']),
            sum(x['values']['approval'] for x in view['rows']))


def current(view):
    return sorted((r['key'],r['values']['quantity'],r['values']['approval']) for r in view['rows'])


def baseline(spec,evidence,method):
    if spec['boundary']!=evidence['boundary']:
        return 'HOLD'
    if method=='receipt':
        return 'PASS'
    if (spec['boundary']!='before')!=evidence['published']:
        return 'FAIL'
    check = totals if method=='totals' else current
    if check(spec['source'])!=check(evidence['source']):
        return 'FAIL'
    if evidence['published'] and check(spec['copy'])!=check(evidence['copy']):
        return 'FAIL'
    return 'PASS'


def exercise(seed,mode,example=None):
    wall,cpu = perf_counter_ns(),process_time_ns()
    spec = contract(seed,mode)
    ref,setup,setup_cpu = timed(lambda:Publication(spec))
    require(totals(spec['source'])==totals(spec['copy']),'totals not matched')
    with TemporaryDirectory() as temp:
        root = Path(temp)
        marker = token_hex(32).encode()
        (root/'fixture-only').write_bytes(marker)
        for name,key in (('backup','copy'),('live','source')):
            with (root/(name+'.json')).open('xb') as f:
                f.write(canonical(spec[key]))
        prior = perf_counter_ns()
        p = subprocess.run([sys.executable,'-I','-B','-S',str(Path(__file__).with_name(
            'publication_worker.py').resolve()),mode],cwd=temp,capture_output=True,timeout=45,input=marker)
        child = perf_counter_ns()-prior
        code,child_cpu,peak = map(int,p.stdout.split())
        require(not p.stderr and code==p.returncode and code in (0,51,52),'unobserved child boundary')
        copy = root/'restored'
        e = dict(schema=1,plan_id=ref.version,boundary={0:'normal',51:'before',52:'after'}[code],
                 backup=sha256((root/'backup.json').read_bytes()).hexdigest(),
                 source=read(root/'live.json'),staged=(root/'working').exists(),
                 published=copy.exists(),copy=read(copy/'state.json') if copy.exists() else None)
        require(e['source']==spec['source'] and e['backup']==spec['backup'],'changed control')
        if example is not None:
            for name,value in [('plan',spec),('readback',e)]:
                (example/(name+'.json')).write_text(pretty(value),encoding='utf8')
        scores = {}
        order = list(METHODS)
        Random(7853+seed).shuffle(order)
        for method in order:
            if method=='complete':
                detail,elapsed,used = timed(lambda:ref.review(e))
                verdict = detail['status']
            else:
                verdict,elapsed,used = timed(lambda:baseline(spec,e,method))
            scores[method] = verdict,elapsed,used
        require(ref.review(dict(e,boundary=None))['status']=='HOLD' and
                ref.review(dict(e,source=None))['status']=='HOLD','missing evidence accepted')
        if e['published']:
            partial = dict(e['copy'],complete=False)
            require(ref.review(dict(e,copy=partial))['status']=='HOLD','partial read accepted')
    used = process_time_ns()-cpu
    elapsed = perf_counter_ns()-wall
    require(detail['status']==('PASS' if mode in CLEAN else 'FAIL'),'unexpected publication')
    return dict(rep=seed,mode=mode,records=len(spec['copy']['rows']),plan=ref.version,
                evidence=digest(e),exit=code,published=int(e['published']),staged=int(e['staged']),
                calls=1,views=1+int(e['published']),backup_checks=1,setup_ns=setup,setup_cpu=setup_cpu,
                child_ns=child,child_cpu=child_cpu,child_peak=peak,wall_ns=elapsed,cpu_ns=used,
                peak=peak_bytes(),**{key:scores[key][0] for key in METHODS},
                **{key+'_ns':scores[key][1] for key in METHODS},
                **{key+'_cpu':scores[key][2] for key in METHODS})


def evaluate(seed):
    order = list(MODES)
    Random(seed).shuffle(order)
    return [exercise(seed,m) for m in order]


def summary(rows,reps=REPS):
    rows = list(rows)
    groups = {(int(r['rep']),r['mode']):r for r in rows}
    require(len(groups)==len(rows)==len(reps)*len(MODES),'unpaired publication trials')
    for rep in reps:
        for m in MODES:
            r = groups[rep,m]
            spec = contract(rep,m)
            require(digest(spec)==r['plan'] and int(r['records'])==len(spec['copy']['rows']),
                    'changed reference')
            published = m!='before'
            require([int(r[k]) for k in ('published','staged','calls','views','backup_checks','exit')]==[
                int(published),int(m in ('before','early')),1,1+int(published),1,
                dict(normal=0,before=51,after=52)[spec['boundary']]],'incorrect state or cost')
            require(all(int(r[k])>0 for k in ('child_ns','wall_ns','setup_ns','peak')) and
                    int(r['child_cpu'])>=0 and int(r['child_peak'])>0,
                    'missing cost')
            for k in METHODS:
                require(r[k] in ('PASS','FAIL') and int(r[k+'_ns'])>=0,'unexpected result')
            require((r['complete']=='PASS')==(m in CLEAN),'wrong reconstruction')
    for mode in MODES:
        xs = [groups[i,mode] for i in reps]
        for method in METHODS:
            rejected = [int(r[method]=='FAIL') for r in xs]
            gains = [x-int(r['current']=='FAIL') for x,r in zip(rejected,xs)]
            def ms(key):
                return round(median(int(r[key]) for r in xs)/1e6,5)
            yield dict(mode=mode,method=method,n=len(xs),flagged=sum(rejected),
                       vs_current=round(mean(gains),6),
                       half95=round(1.96*stdev(gains)/len(xs)**.5,6) if len(xs)>1 else None,
                       prepare_ms=ms('setup_ns') if method=='complete' else None,
                       review_ms=ms(method+'_ns'),child_ms=ms('child_ns'),wall_ms=ms('wall_ns'),
                       avg_parent_cpu_ms=round(mean(int(r['cpu_ns']) for r in xs)/1e6,5),
                       avg_child_cpu_ms=round(mean(int(r['child_cpu']) for r in xs)/1e6,5),
                       peak=max(int(r['peak']) for r in xs),
                       child_peak=max(int(r['child_peak']) for r in xs) or None)


def main(path,reps=REPS,workers=2):
    path.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(workers) as pool:
        for i,group in enumerate(pool.map(evaluate,reps),1):
            rows.extend(group)
            if i%10==0:
                print(i,len(rows),flush=True)
    save(path/'pairs.csv',rows)
    save(path/'summary.csv',summary(rows,reps))
    exercise(951,'history',path)


if __name__=='__main__':
    main(Path(sys.argv[1]))
