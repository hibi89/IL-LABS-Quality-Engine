"""Compare a paid empty-block observation with first-hit contrasts."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, stdev
import sys

from quality_engine.census import MODES as CENSUS
from quality_engine.confirmation import MODES as CONFIRM
from quality_engine.contracts import require
from quality_engine.transfer import STRATEGIES
from .contrast import BUDGETS, MODES, summary as totals
from .paired import save, trial
from .time_exchange import peak_bytes

REPS = range(6000,6150)
METHODS = ('random','pairwise','rotation','7','8','9','15-hull','nearD','combined',*CENSUS)
PAID = ('paid_scan','paid_opposite','paid_adjacent','paid_cover','paid_finish','paid_spread')


def evaluate(rep, modes=MODES, caps=BUDGETS, *, designs_to_test=METHODS, confirm=False):
    designs = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]
    def base(j,m):
        return 'ok',(),(m&3,)
    products = [[dict(shape=[1,0,0,0,0], history=dict(version=1,dimension=6,
                 stats={k:[100,70 if k=='holes' else 40] for k in STRATEGIES}))]]
    result = []
    for i,mode in enumerate(modes):
        shift = (rep+i)%len(designs_to_test)
        methods = designs_to_test[shift:]+designs_to_test[:shift]
        for row in trial(rep, designs, base, products, 20, methods, mode, caps,
                         locality=True, neighborhood=True, contrasts=True, census=True, confirmation=confirm):
            result.append(dict(row,worker_peak=peak_bytes()))
    return result


def inspect(row):
    name,budget,paid = row['method'],int(row['budget']),int(row['paid'])
    require(int(row['training'])==20 and paid+20==budget,'unbalanced calls')
    require(0<=int(row['pilot'])<=paid and 0<=int(row['minimum'])<=int(row['peak'])<=64,
            'bad allocation')
    require(0<=int(row['switches'])<paid and int(row['worker_peak'])>0, 'bad costs')
    require(len(row['trace_id'])==len(row['task_id'])==64, 'missing trace')
    n,count = int(row['total']),int(row['found'])
    times = [int(row[k]) if row[k] else None for k in ('first','at80','at95')]
    require([bool(t) for t in times]==[count>0,100*count>=80*n,100*count>=95*n],
            'wrong reach')
    reached = list(filter(None,times))
    require(reached==sorted(reached), 'wrong order')
    if name not in CONFIRM:
        require(all(row.get(k) in (None,'') for k in
                    ('single_at','single_block','chosen','paid_confirm')), 'unexpected confirmation')
    if name not in CENSUS and name not in CONFIRM:
        require(all(row[k] in (None,'') for k in PAID), 'unexpected census')
        return
    calls = [int(row[k]) for k in PAID]
    if name in CONFIRM:
        extra = int(row['paid_confirm'])
        calls.append(extra)
        require(not calls[3] and (not extra or (row['chosen'] not in (None,'') and
                0<=int(row['chosen'])<20 and name!='no-confirm')), 'incorrect confirmation cost')
        if row['single_at']:
            require(64<=int(row['single_at'])<=paid and int(row['peak'])==64 and
                    0<=int(row['single_block'])<20, 'invalid single observation')
        if name=='no-completion':
            require(not calls[4],'unexpected second completion')
    require(min(calls)>=0 and sum(calls)+int(row['probes'])<=paid, 'double billing')
    require(sum(calls)<=max(0,paid-160), 'early intervention')
    empty = row['empty_at']
    if empty:
        require(64<=int(empty)<=paid and int(row['peak'])==64
                and 0<=int(row['clean_block'])<20, 'incomplete empty block')
        require(row['mode'].startswith('sparse'),'clean block is impossible')
    if name!='without-empty':
        require(sum(calls[1:])<=(paid-int(empty) if empty else 0),'missing empty observation')
    if name in ('without-cover','without-audit','census-only'):
        require(not calls[3],'unexpected projection')
    if name in ('without-audit','census-only'):
        require(not sum(calls[1:4]),'unexpected contrasts')
    if name in ('without-finish','census-only'):
        require(not calls[4],'unexpected completion')
    repeat = row['repeat_at']
    if repeat:
        require(2<=int(repeat)<=paid and row['mode'] not in ('exact','sparseExact'),
                'unsupported repeated observation')
    else:
        require(not calls[4] and (name in CONFIRM or not calls[5]), 'missing repeat')
    if row['census_stop_at']:
        require(row['census_stop']=='broad' and repeat and
                int(repeat)<int(row['census_stop_at'])<=paid, 'wrong stop')
    require((row['census_stop']=='small')==(budget==180),'wrong small-budget fallback')


def summary(rows,reps=REPS,*,methods=METHODS,confirm=False):
    rows = list(rows)
    expected = len(MODES)*len(BUDGETS)*len(methods)*len(reps)
    require(len(rows)==expected,'incomplete study')
    index = {}
    for r in rows:
        inspect(r)
        key = (r['mode'],int(r['rep']),int(r['budget']),r['method'])
        require(key not in index,'duplicate trial')
        index[key] = r
    for m in MODES:
        for i in reps:
            task = index[m,i,180,'7']['task_id']
            for b in BUDGETS:
                for k in methods:
                    row = index[m,i,b,k]
                    require(row['task_id']==task,'unequal task')
                    if b==180 and (k in CENSUS or k in CONFIRM):
                        base = index[m,i,b,'nearD']
                        require(all(row[a]==base[a] for a in ('trace_id','found','first','at95')),
                                'different small-budget calls')
    def pct(m,i,b,k):
        row = index[m,i,b,k]
        return 100*int(row['found'])/int(row['total'])
    for row in totals(rows,reps,methods):
        key,b = row['method'],int(row['budget'])
        modes = MODES[-3:] if row['mode']=='pairMean' else (row['mode'],)
        own = [index[m,i,b,key] for m in modes for i in reps]
        info = {'paid_total':sum(int(x['paid']) for x in own),
                'training_total':sum(int(x['training']) for x in own)}
        fields = ('empty_at','repeat_at','census_stop_at','census_reused',*PAID)
        if confirm:
            fields += ('single_at','paid_confirm')
        for field in fields:
            values = [int(x[field]) for x in own if x[field] not in ('',None)]
            info[field+'_n'] = len(values)
            info[field+'_mean'] = round(mean(values),4) if values else None
        refs = [('combined','vs_combined'),('7','vs_7')]
        if confirm:
            refs.append(('census','vs_census'))
        for ref,tag in refs:
            differences = [mean(pct(m,i,b,key)-pct(m,i,b,ref) for m in modes) for i in reps]
            info[tag] = round(mean(differences),4)
            info[tag+'_half95'] = round(1.96*stdev(differences)/len(reps)**.5,4)
        yield dict(row,**info)


def main(folder):
    if not __debug__:
        raise RuntimeError('assertions required')
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(4) as pool:
        for i,group in enumerate(pool.map(evaluate,REPS),1):
            rows.extend(group)
            if i%5==0:
                print(i,len(rows),flush=True)
    save(folder/'pairs.csv', rows)
    save(folder/'summary.csv',summary(rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
