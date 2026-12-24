"""Two local workers. Observe actual timings, then verify without another write."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from statistics import mean,median,stdev
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter_ns, process_time_ns

from quality_engine.contracts import pretty, require
from quality_engine.linearize import check
from .paired import save
from .time_exchange import peak_bytes

MODES = ('normal','blind','silent','swapped')
REPS = range(150)
INITIAL = dict(stock=17, version=1)
QUANTITIES = (2,5)


def step(state,op):
    if op['version'] != state['version']:
        return state,dict(applied=False)
    return dict(stock=state['stock']-op['take'],version=state['version']+1), dict(applied=True)


def inspect(path):
    connection = sqlite3.connect(path)
    try:
        row, = connection.execute('select stock, version from bin')
        return dict(stock=row[0],version=row[1])
    finally:
        connection.close()


def attempt(path, start, name, quantity, mode, ready):
    connection = sqlite3.connect(path,timeout=5)
    calls = 0
    answer = None
    a = perf_counter_ns()-start
    try:
        calls += 1
        record, = connection.execute('select stock, version from bin')
        require(record==(17,1),'unexpected worker snapshot')
        ready.wait(timeout=10)
        target = (record[0]-quantity,record[1]+1)
        calls += 1
        with connection:
            if mode=='blind':
                changed = connection.execute('update bin set stock=?, version=?',target).rowcount
            else:
                changed = connection.execute('update bin set stock=?, version=? where version=?',
                                             (*target, record[1])).rowcount
                if mode=='silent' and not changed:
                    calls += 1
                    connection.execute('update bin set stock=?, version=?',target)
        answer = dict(applied=(not changed if mode=='swapped' else bool(changed)))
    except Exception:
        ready.abort()
    finally:
        connection.close()
    b = perf_counter_ns()-start
    entry = dict(id=name,start=a,end=b,response=answer,op=dict(take=quantity,version=1))
    return entry,calls


def run(folder, rep, mode):
    require(mode in MODES,'bad fixture')
    wall,cpu = perf_counter_ns(),process_time_ns()
    with TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp)/'stock.db'
        connection = sqlite3.connect(path)
        try:
            with connection:
                connection.execute('create table bin(stock integer, version integer)')
                connection.execute('insert into bin values(17,1)')
        finally:
            connection.close()
        start = perf_counter_ns()
        initial = inspect(path)
        ready = Barrier(2)
        jobs = list(zip(('a','b'),QUANTITIES,strict=True))
        if rep%2:
            jobs.reverse()
        with ThreadPoolExecutor(2) as pool:
            tasks = [pool.submit(attempt,path,start,k,q,mode,ready) for k,q in jobs]
            values = [f.result(timeout=25) for f in tasks]
        final = inspect(path)
        evidence = dict(initial=initial,events=[x[0] for x in values],final=final)
        work = 2 + sum(x[1] for x in values)
        end = perf_counter_ns()
    verify = perf_counter_ns()
    result = evaluate(**evidence)
    done,used = perf_counter_ns(),process_time_ns()-cpu
    return dict(rep=rep,mode=mode,**result,calls=work,setup_ns=start-wall,db_ns=end-start,
                check_ns=done-verify,wall_ns=done-wall,cpu_ns=used,peak=peak_bytes()),evidence


def evaluate(initial,events,final):
    require(initial==INITIAL and len(events)==2, 'wrong starting point')
    require({r['id']:r['op'] for r in events}=={
        'a':dict(take=2,version=1),'b':dict(take=5,version=1)}, 'wrong operation')
    verified = check(initial,events,final,step)
    outcomes = [r['response'] for r in events]
    replies = ('HOLD' if None in outcomes else
               'PASS' if outcomes.count(dict(applied=True))==outcomes.count(dict(applied=False))==1
               else 'FAIL')
    readback = 'HOLD' if final is None else 'PASS' if final in (
        dict(stock=15,version=2),dict(stock=12,version=2)) else 'FAIL'
    return dict(reply=replies,readback=readback,together=verified['status'],
                stock=final.get('stock') if final else None,overlap=verified['overlaps'],
                first=verified['witness'][0] if verified['witness'] else None,
                checked=verified['checked'],reason=verified['reason'],observation=verified['observation'])


def summary(rows,traces,reps=REPS):
    rows = list(rows)
    index = {(int(x['rep']),x['mode']):x for x in rows}
    require(len(rows)==len(index)==len(reps)*len(MODES),'incomplete measurements')
    require(set(traces)==set(MODES),'incomplete traces')
    def value(v):
        return '' if v is None else str(v)
    for mode in MODES:
        require(set(traces[mode])=={str(i) for i in reps},'missing observed history')
        for rep in reps:
            for key,v in evaluate(**traces[mode][str(rep)]).items():
                require(value(index[rep,mode][key])==value(v),'changed history')
        group = [index[i,mode] for i in reps]
        for r in group:
            require(all(r[k] in ('PASS','HOLD','FAIL') for k in ('reply','readback','together')),
                    'unknown verdict')
            require(4<=int(r['calls'])<=7 and int(r['overlap']) in (0,1),'bad call accounting')
            if r['together']!='HOLD':
                require(int(r['calls'])==(7 if mode=='silent' else 6),'incorrect work')
                require(r['first'] in ('a','b') if r['together']=='PASS' else not r['first'],
                        'witness mismatch')
                if r['together']=='PASS':
                    require(r['reply']==r['readback']=='PASS' and
                            int(r['stock'])==(15 if r['first']=='a' else 12),'impossible witness')
        def v(field):
            return [int(x[field]) for x in group]
        delta = [(int(index[i,mode]['wall_ns'])-int(index[i,'normal']['wall_ns']))/1e6 for i in reps]
        verdicts = {key+'_'+status.lower():sum(r[key]==status for r in group)
                    for key in ('reply','readback','together') for status in ('PASS','FAIL','HOLD')}
        yield dict(mode=mode,n=len(reps),**verdicts,overlap=sum(v('overlap')),
                   stored15=sum(value(x['stock'])=='15' for x in group),
                   stored12=sum(value(x['stock'])=='12' for x in group),
                   calls=sum(v('calls')),checked=sum(v('checked')),
                   wall_ms=round(median(v('wall_ns'))/1e6,6),cpu_ms=round(mean(v('cpu_ns'))/1e6,6),
                   setup_ms=round(median(v('setup_ns'))/1e6,6),
                   db_ms=round(median(v('db_ns'))/1e6,6),
                   check_ms=round(median(v('check_ns'))/1e6,6),peak=max(v('peak')),
                   delta_ms=round(mean(delta),6),
                   half95_ms=round(1.96*stdev(delta)/len(reps)**.5,6) if len(reps)>1 else None)


def main(folder):
    folder.mkdir(exist_ok=False)
    rows,traces = [],{}
    for i in REPS:
        k = i%len(MODES)
        for mode in MODES[k:]+MODES[:k]:
            row,trace = run(folder,i,mode)
            rows.append(row)
            traces.setdefault(mode,{})[str(i)] = trace
    save(folder/'pairs.csv',rows)
    (folder/'traces.json').write_text(pretty(traces),encoding='utf8',newline='\n')
    save(folder/'summary.csv',summary(rows,traces))


if __name__=='__main__':
    main(Path(sys.argv[1]))
