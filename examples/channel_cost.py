"""Compare one process per reply with one process per conversation. Synthetic only."""
from pathlib import Path
from statistics import mean,median,stdev
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter,process_time

from quality_engine.contracts import canonical,decode_json,digest,read
from quality_engine.receipt import verify_run
from quality_engine.sovia import unpack,consume
from .offline import respond
from .paired import save


REPS = range(2100,2250)


def measure(spec,folder,mode):
    trace,usage = [],[]
    common = [sys.executable,'-B','-m','examples.time_exchange',str(spec),'--out',str(folder)]
    def response(job):
        record = unpack(job,'QE.JOB')
        answer = respond(job)
        trace.append([record[k] for k in ('phase','index','request')]+[answer['payload']['outcome']])
        return canonical(answer)
    t,c = perf_counter(),process_time()
    if mode=='stream':
        with subprocess.Popen(common+['--stream'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as child:
            try:
                while True:
                    line = child.stdout.readline(1_000_001)
                    if not line.endswith(b'\n'):
                        raise ValueError('incomplete result')
                    received = decode_json(line)
                    if received['kind']=='SOVIA.QA.RESULT':
                        break
                    child.stdin.write(response(received)+b'\n')
                    child.stdin.flush()
            finally:
                child.stdin.close()
            code = child.wait(timeout=60)
            usage.append(decode_json(child.stderr.read()))
    else:
        options = []
        while True:
            run = subprocess.run(common+options,capture_output=True,timeout=60)
            code = run.returncode
            usage.append(decode_json(run.stderr))
            if code!=3:
                break
            job = read(folder/'jobs'/(str(len(trace)+1)+'.json'))
            answer = folder/('answer-'+str(len(trace)+1)+'.json')
            answer.write_bytes(response(job))
            options = ['--answer',str(answer)]
    seconds,cpu = perf_counter()-t,process_time()-c
    checked = verify_run(folder)
    delivered = read(folder/'final/sovia.json')
    assert consume(delivered,plan_id=checked['plan_id'])['status']=='HOLD'
    assert mode!='stream' or delivered==received
    report = read(folder/'final/report.json')
    assert code==1 and len(trace)==report['costs']['calls']==checked['calls']<=12
    assert report['minimum']['reason']=='reproduced'
    assert report['minimum']['changes']==['left','right']
    identity = digest([trace,report['cases'],report['status'],report['plan_id'],
                       report['minimum'],report['costs']['phases']])
    return dict(identity=identity,calls=len(trace),starts=len(usage),ms=round(seconds*1000,4),
                cpu=round((cpu+sum(item['cpu'] for item in usage))*1000,4),
                peak=max(item['peak'] for item in usage))


def summary(rows):
    index = {int(r['rep']):r for r in rows}
    if len(rows)!=len(index) or index.keys()!=set(REPS):
        raise ValueError('wrong population')
    for r in rows:
        if (r['file_identity']!=r['stream_identity'] or r['file_calls']!=r['stream_calls']
                or int(r['file_starts'])!=int(r['file_calls'])+1 or int(r['stream_starts'])!=1):
            raise ValueError('different observations or calls')
    for k in ('calls','starts','ms','cpu','peak'):
        a,b = [[float(x[p+'_'+k]) for x in rows] for p in ('file','stream')]
        diff = [y-x for x,y in zip(a,b)]
        yield dict(metric=k,n=len(rows),file_median=median(a),stream_median=median(b),
                   file_mean=round(mean(a),4),stream_mean=round(mean(b),4),delta=round(mean(diff),4),
                   half95=round(1.96*stdev(diff)/len(diff)**.5,4),
                   median_saving_pct=round(100*(1-median(b)/median(a)),3) if median(a) else None)


def run_pair(r):
    modes = ('file','stream') if r%2==0 else ('stream','file')
    with TemporaryDirectory() as tmp:
        spec = Path(tmp)/'input.json'
        settings = read(Path(__file__).with_name('exchange.json'))
        spec.write_bytes(canonical(settings|dict(seed=812+20*r)))
        pair = {m:measure(spec,Path(tmp)/m,m) for m in modes}
        assert pair['file']['identity']==pair['stream']['identity']
        return dict(rep=r,first=modes[0],**{m+'_'+k:v for m in ('file','stream') for k,v in pair[m].items()})


def main(path):
    path.mkdir(exist_ok=False)
    data = []
    for r in REPS:
        record = run_pair(r)
        data.append(record)
        # Preserve a completed pair on disk between process boundaries.
        (path/(str(r)+'.json')).write_bytes(canonical(record))
        if len(data)%10==0:
            print(len(data),flush=True)
    save(path/'pairs.csv',data)
    save(path/'summary.csv',summary(data))


if __name__=='__main__':
    main(Path(sys.argv[1]))
