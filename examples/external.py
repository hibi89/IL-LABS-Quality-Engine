"""A self-contained JSON-lines exchange example with an order-sensitive synthetic total."""
from pathlib import Path
import subprocess
import sys

from quality_engine.contracts import canonical,decode_json,read
from quality_engine.exchange import reply
from quality_engine.sovia import consume,unpack


def respond(job):
    x = unpack(job,'QE.JOB')['request']['input']
    items = [v for k,v in [('left',1),('right',4)] if x[k]]
    if x['reverse']:
        items.reverse()
    total = sum(items)+int(items==[4,1])
    return reply(job,dict(status='ok',value={'total':total}))


def main(path):
    spec = Path(__file__).with_name('external.json')
    # Fixed local engine invocation. Nothing from a request selects a command.
    args = [sys.executable,'-B','-m','quality_engine','exchange',str(spec),'--out',str(path),'--stream']
    with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
        try:
            while True:
                raw = child.stdout.readline(1_000_001)
                if not raw.endswith(b'\n'):
                    raise ValueError('incomplete engine message')
                received = decode_json(raw)
                if received['kind']=='SOVIA.QA.RESULT':
                    plan_id = read(path/'final/report.json')['plan_id']
                    print(consume(received,plan_id=plan_id))
                    break
                child.stdin.write(canonical(respond(received))+b'\n')
                child.stdin.flush()
        finally:
            child.stdin.close()
        if child.wait(timeout=30)!=1:
            raise ValueError('expected an example HOLD')
    report = read(path/'final/report.json')
    if report['pairs']['declared']!='FAIL' or report['costs']['calls']!=15:
        raise ValueError('unexpected demonstration result')
    print('15 calls, paired difference confirmed. Open',path/'final/report.html')


if __name__=='__main__':
    main(Path(sys.argv[1]))
