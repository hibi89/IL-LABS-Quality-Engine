"""Crash and restore a disposable SQLite store using only the fixed local worker."""
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from secrets import token_hex
from statistics import mean, median, stdev
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns
import sqlite3
import subprocess
import sys

from quality_engine.campaign import Adapter, audit
from quality_engine.campaign_report import export
from quality_engine.contracts import digest, pretty, require
from quality_engine.receipt import verify_run
from quality_engine.recovery import Recovery, exercise
from .paired import save
from .time_exchange import peak_bytes

MODES = ('ok','split','duplicate','latest')
FRESH = [17,4,[]]
ONCE = [14,7,['A']]
TWICE = [12,9,['A','B']]
RESUMED = [15,6,['A','C']]


def inventory(current,backup=None,restored=None):
    return dict(current=current,backup=backup,restored=restored)


def checkpoints():
    def step(op,state,kind='APPLIED',point='done'):
        return dict(id=op,event=op,state=state,receipt=dict(kind=kind,point=point))
    return [step('cancel',inventory(FRESH),'CANCELLED','debit'),
            step('before',inventory(FRESH),'INTERRUPTED','debit'),
            step('after',inventory(ONCE),'INTERRUPTED','commit'),
            step('again',inventory(ONCE)),
            step('copy',inventory(ONCE,ONCE)),
            step('next',inventory(TWICE,ONCE)),
            step('restore',inventory(TWICE,ONCE,ONCE)),
            step('resume',inventory(TWICE,ONCE,RESUMED))]


def connect(path):
    return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True,timeout=5))


def view(path):
    if not path.exists():
        return None
    with connect(path) as c:
        c.execute('PRAGMA query_only=ON')
        require(c.execute('PRAGMA integrity_check').fetchone()==('ok',),'damaged fixture')
        amounts = [a for a, in c.execute('SELECT amount FROM stores ORDER BY id')]
        ids = [v for v, in c.execute('SELECT id FROM done ORDER BY id')]
        return amounts+[ids]


def copy_to(source,target):
    with target.open('xb'):
        pass
    with connect(source) as c, connect(target) as dest:
        c.backup(dest)


class Warehouse:
    def __init__(self,root,mode,costs):
        self.mode, self.costs = mode,costs
        self.current = root/'inventory.db'
        self.backup = root/'snapshot.db'
        self.recovered = root/'recovered.db'
        self.nonce = token_hex(32).encode()
        (root/'fixture-only').write_bytes(self.nonce)
        with closing(sqlite3.connect(self.current)) as c:
            c.execute('CREATE TABLE stores(id INTEGER PRIMARY KEY, amount INTEGER NOT NULL)')
            c.execute('CREATE TABLE done(id TEXT PRIMARY KEY)')
            c.executemany('INSERT INTO stores VALUES (?,?)',[(1,17),(2,4)])
            c.commit()

    def interrupt(self,op):
        fault = 'split' if self.mode=='split' else 'debit'
        flag,code = (fault,41) if op=='before' else ('commit',42)
        args = [sys.executable,'-I','-B','-S',str(Path(__file__).with_name('durable_worker.py').resolve()),flag]
        result = subprocess.run(args,cwd=self.current.parent,input=self.nonce,capture_output=True,
                                timeout=15,check=False)
        require(result.returncode==code and not result.stderr,'unexpected child interruption')
        point,cpu,peak = map(int,result.stdout.split())
        require(point==code and cpu>=0 and peak>0,'wrong child marker')
        self.costs.append((cpu,peak))
        return dict(kind='INTERRUPTED',point='debit' if code==41 else 'commit')

    def perform(self,op):
        if op in ('before','after'):
            return self.interrupt(op)
        if op=='copy':
            copy_to(self.current,self.backup)
        elif op=='restore':
            copy_to(self.current if self.mode=='latest' else self.backup,self.recovered)
        else:
            path = self.recovered if op=='resume' else self.current
            key,amount = {'cancel':('A',3),'again':('A',3),'next':('B',2),'resume':('C',-1)}[op]
            with connect(path) as c:
                c.execute('BEGIN IMMEDIATE')
                new = c.execute('INSERT OR IGNORE INTO done VALUES (?)',(key,)).rowcount
                if new or self.mode=='duplicate':
                    c.execute('UPDATE stores SET amount=amount-? WHERE id=1',(amount,))
                    if op=='cancel':
                        c.rollback()
                        return dict(kind='CANCELLED',point='debit')
                    c.execute('UPDATE stores SET amount=amount+? WHERE id=2',(amount,))
                c.commit()
        return dict(kind='APPLIED',point='done')

    def reopen(self):
        return inventory(*(view(p) for p in (self.current,self.backup,self.recovered)))


def trial(mode,costs):
    require(mode in MODES,'invalid fixture')
    @contextmanager
    def factory():
        with TemporaryDirectory(prefix='qe-drill-') as directory:
            yield Warehouse(Path(directory),mode,costs)
    source = Path(__file__)
    identity = digest([mode,sha256(source.read_bytes()).hexdigest(),
                       sha256(source.with_name('durable_worker.py').read_bytes()).hexdigest()])
    return Recovery(identity,'transfer-v1',inventory(FRESH),checkpoints(),factory)


def demonstrate(folder,mode):
    costs = []
    req = dict(schema=1,run_id='durable-'+mode,adapter='inventory',revision=mode,
               policy='legacy7',seed=914,dimension=2,count=1,rows=[dict(a=False,b=False)],
               clock=0,state='fresh',budget=25,screen=4)
    adapter = Adapter('inventory','disk-v1','balance-v1',lambda i,x:dict(total=21),
                      lambda i,x,y:y==dict(total=21),drill=trial(mode,costs))
    result = audit(req,adapter,folder,stop_after=6)
    require(result['status']=='PAUSED' and not costs,'pause must precede the entire drill')
    export(folder,result)
    verify_run(folder)
    result = audit(req,adapter,folder,resume=True)
    export(folder,result)
    verify_run(folder)
    before = costs.copy()
    require(audit(req,adapter,folder,resume=True)==result and costs==before,'replayed worker')
    return result


def measure(index,mode,examples=None):
    costs = []
    start,cpu = perf_counter_ns(),process_time_ns()
    result = exercise(trial(mode,costs),budget=17)
    wall,used = perf_counter_ns()-start,process_time_ns()-cpu
    if examples is not None:
        examples[mode]=result
    require(result['closed'] and all(r['reply_matches'] for r in result['trace']),'missing receipt')
    return dict(repeat=index,mode=mode,steps=result['actions'],calls=result['calls'],
                probes=result['probes'],skipped=len(result['not_run']),status=result['status'],
                first=result['trace'][-1]['id'] if result['status']=='FAIL' else None,
                receipt_only='PASS',reason=result['reason'],trace=result['evidence'],
                wall_ns=wall,cpu_ns=used,peak_bytes=peak_bytes(),children=len(costs),
                worker_cpu_ns=sum(c for c,_ in costs),worker_peak=max(v for _,v in costs))


def summary(rows,traces):
    rows = list(rows)
    require(len(rows)==600 and set(traces)==set(MODES),'incomplete measurements')
    control = {int(r['repeat']):int(r['wall_ns']) for r in rows if r['mode']=='ok'}
    plan = checkpoints()
    for mode,n in zip(MODES,(8,2,4,7)):
        group = [r for r in rows if r['mode']==mode]
        require(sorted(int(r['repeat']) for r in group)==list(range(150)),'missing pairs')
        sample = traces[mode]
        trace = sample['trace']
        failed = mode!='ok'
        require(len(trace)==n and sample['closed'] and sample['calls']==2*n+1 and
                sample['initial_id']==digest(inventory(FRESH)) and
                sample['not_run']==[s['id'] for s in plan[n:]],'incomplete trace')
        for i,item in enumerate(trace):
            require(item['id']==plan[i]['id'] and item['reply_matches'] and
                    item['response']==plan[i]['receipt'] and
                    item['expected_id']==digest(plan[i]['state']) and
                    (item['state_id']==item['expected_id'])==item['state_matches']==(
                        i<n-1 or not failed),'unexpected checkpoint')
        first = plan[n-1]['id'] if failed else ''
        for r in group:
            require(int(r['steps'])==n and int(r['probes'])==n+1 and int(r['skipped'])==8-n
                    and int(r['calls'])==2*n+1 and r['trace']==sample['evidence']
                    and r['receipt_only']=='PASS' and (r['first'] or '')==first and
                    r['status']==sample['status']==('FAIL' if failed else 'PASS')
                    and r['reason']==('unexpected_state' if failed else 'confirmed')
                    and int(r['children'])==(1 if n==2 else 2)
                    and all(int(r[k])>0 for k in ('wall_ns','peak_bytes','worker_peak')),
                    'unexpected measured trace')
        delta = [(int(r['wall_ns'])-control[int(r['repeat'])])/1e6 for r in group]
        def ms(field):
            return round(mean(int(r[field]) for r in group)/1e6,4)
        yield dict(mode=mode,repeats=150,steps=n,probes=n+1,calls=2*n+1,first=first,
                   replies_detected=0,reopened_detected=150*int(failed),
                   median_ms=round(median(int(r['wall_ns']) for r in group)/1e6,4),
                   delta_ms=round(mean(delta),4),half95=round(1.96*stdev(delta)/150**.5,4),
                   parent_cpu_ms=ms('cpu_ns'),child_cpu_ms=ms('worker_cpu_ns'),
                   parent_peak=max(int(r['peak_bytes']) for r in group),
                   child_peak=max(int(r['worker_peak']) for r in group))


def main(folder):
    folder.mkdir(exist_ok=False)
    for mode in MODES:
        result = demonstrate(folder/mode,mode)
        print(mode,result['status'],result['costs']['calls'],result['recovery']['reason'],flush=True)
    examples = {}
    rows = [measure(i,MODES[(i+j)%4],examples if not i else None)
            for i in range(150) for j in range(4)]
    (folder/'traces.json').write_text(pretty(examples),encoding='utf8',newline='\n')
    save(folder/'pairs.csv',rows)
    save(folder/'summary.csv',summary(rows,examples))


if __name__=='__main__':
    main(Path(sys.argv[1]))
