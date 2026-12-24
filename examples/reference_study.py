"""Paired observation versus separately specified shuttle capacity, all 64 inputs."""
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import mean, median, stdev
from time import perf_counter_ns, process_time_ns
import sys

from quality_engine.campaign import Adapter, audit
from quality_engine.campaign_report import export
from quality_engine.contracts import digest, pretty, require
from quality_engine.receipt import verify_run
from quality_engine.reference import Reference
from .paired import save
from .time_exchange import peak_bytes

MODES = ('correct', 'one', 'shared')
DOCUMENT = (b'Capacity 11. Group 1..4, reservations 3..6, returns 0..3. '
            b'Each returned reservation frees one seat. Example 4,5,2 leaves 4.\n')


def contract():
    cases = []
    for a,b,c,d,e,f in product((False,True), repeat=6):
        row = dict(a=a,b=b,c=c,d=d,e=e,f=f)
        group, paid, cancelled = 1 + a + 2*b, 3 + c + 2*d, e + 2*f
        example = (group,paid,cancelled) == (4,5,2)
        free = 4 if example else 11 - (group + paid - cancelled)
        cases.append(dict(index=0, input=row, rule='capacity', sources=['seats'],
                          kind='example' if example else 'derived', expect=dict(free=free)))
    return dict(schema=1, id='shuttle-v1', sources={'seats':sha256(DOCUMENT).hexdigest()},
                cases=cases)


def build():
    return Reference(contract(), {'seats':DOCUMENT})


def capacity(row, broken):
    occupied = 4 + sum(w*row[k] for k,w in zip('abcd',(1,2,1,2)))
    if not broken:
        occupied -= int(row['e']) + 2*row['f']
    return {'free':11-occupied}


def example(mode='shared'):
    require(mode in MODES, 'unknown fixture')
    request = dict(schema=1,run_id='shuttle-'+mode,adapter='shuttle',revision=mode,
                   policy='legacy7',seed=913,dimension=6,count=1,rows=[dict.fromkeys('abcdef',False)],
                   clock=0,state='empty',budget=88,screen=64)
    return request, Adapter('shuttle','v1','seating-v1',
                            lambda i,x: capacity(x,mode!='correct'),build())


def measure(seed, mode, inputs):
    start, cpu = perf_counter_ns(), process_time_ns()
    ref = build()
    ready = perf_counter_ns()
    pairs = [(row, capacity(row,mode=='shared'),capacity(row,mode!='correct')) for row in inputs]
    ran = perf_counter_ns()

    def relative():
        return [i for i,(_,x,y) in enumerate(pairs) if x!=y]

    def fixed():
        bad = []
        for i,(row,x,y) in enumerate(pairs):
            decisions = [ref(0,row,v).verdict for v in (x,y)]
            require(all(v in ('FAIL','PASS') for v in decisions),'out of scope')
            if 'FAIL' in decisions:
                bad.append(i)
        return bad

    output, timings = {}, {}
    methods = (relative,fixed) if seed%2 else (fixed,relative)
    for method in methods:
        before = perf_counter_ns()
        output[method.__name__] = method()
        timings[method.__name__] = perf_counter_ns()-before
    used, wall = process_time_ns()-cpu, perf_counter_ns()-start
    bad = [j for j,x in enumerate(inputs) if mode!='correct' and (x['e'] or x['f'])]
    require(output['fixed']==bad and output['relative']==(bad if mode=='one' else []),
            'unexpected discrepancy')
    return dict(repeat=seed,mode=mode,calls=128,points=len(pairs),affected=len(bad),
                pair=len(output['relative']),verified=len(output['fixed']),first=(
                    2*(bad[0]+1) if bad else None),trace=digest(pairs),setup_ns=ready-start,
                measure_ns=ran-ready,pair_ns=timings['relative'],fixed_ns=timings['fixed'],
                wall_ns=wall,cpu_ns=used,peak_bytes=peak_bytes())


def summary(rows):
    rows = list(rows)
    require(len(rows)==450, 'incomplete measurements')
    for mode in MODES:
        group = [r for r in rows if r['mode']==mode]
        n = 0 if mode=='correct' else 48
        expected = [48,48] if mode=='one' else [0,n]
        require(sorted(int(r['repeat']) for r in group)==list(range(150)), 'unpaired')
        require(len({r['trace'] for r in group})==1, 'unstable observations')
        for r in group:
            require(int(r['calls'])==128 and int(r['points'])==64 and int(r['affected'])==n
                    and [int(r['pair']),int(r['verified'])]==expected and
                    str(r['first'] or '')==('4' if n else '') and int(r['peak_bytes'])>0
                    and int(r['wall_ns'])>0 and int(r['cpu_ns'])>=0, 'bad observation')
        delta = [(int(r['fixed_ns'])-int(r['pair_ns']))/1e6 for r in group]
        costs = {k[:-3]+'_ms':round(median(int(r[k]) for r in group)/1e6,5)
                 for k in ('setup_ns','measure_ns','pair_ns','fixed_ns','wall_ns')}
        yield dict(mode=mode,repeats=150,calls=128,points=64,affected=n,relative=expected[0],
                   fixed=n,first=4 if n else None,**costs,extra_ms=round(mean(delta),5),
                   half95=round(1.96*stdev(delta)/150**.5,5),
                   avg_cpu_ms=round(mean(int(r['cpu_ns']) for r in group)/1e6,5),
                   peak_bytes=max(int(r['peak_bytes']) for r in group))


def demo(folder):
    folder.mkdir(exist_ok=False)
    spec = contract()
    rows = [dict(index=0,input=r['input'],value=capacity(r['input'],True)) for r in spec['cases']]
    observed = dict(schema=1,revision='shared',reference_id=digest(spec),rows=rows)
    (folder/'seats.txt').write_bytes(DOCUMENT)
    for name, data in (('rules',spec),('observed',observed)):
        (folder/(name+'.json')).write_text(pretty(data),encoding='utf8',newline='\n')
    for mode in ('correct','shared'):
        req, adapter = example(mode)
        target = folder/mode
        pause = audit(req,adapter,target,stop_after=9)
        export(target,pause)
        verify_run(target)
        result = audit(req,adapter,target,resume=True)
        export(target,result)
        verify_run(target)
        print(mode,result['status'],result['counts'],result['costs']['calls'])
    inputs = [r['input'] for r in spec['cases']]
    rows = [measure(i,MODES[(i+j)%3],inputs) for i in range(150) for j in range(3)]
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    demo(Path(sys.argv[1]))
