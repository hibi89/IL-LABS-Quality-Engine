"""Local-only challenge of concentration with paid one-bit controls."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean
import sys

from .paired import trial,save,summarize
from .switch import contrasts,CAPS,MODES

SEEDS = range(1350,1500)
CONFIRM = range(1500,1650)


def evaluate(rep):
    confirm = rep in CONFIRM
    out = []
    for d in (6,10):
        options = ('near3','nearD') if confirm else ('15-switch12','near0','near1','near3')
        methods = ('7' if d==6 else 'random','15-hull',*options)
        designs = [dict(changes=dict.fromkeys(range(d),True)) for _ in range(20)]
        def base(j,m):
            return 'ok',(),(m&3,)
        modes = MODES+('sparse4','sparse5','sparseExact')
        for mode in modes+(('sparsePair',) if confirm else ()):
            caps = CAPS+(800,) if mode=='exact' and d==6 else CAPS
            out.extend(trial(rep,designs,base,[],20,methods,mode,caps,
                             locality=True,neighborhood=True))
    return out


def controls(data):
    groups = defaultdict(list)
    for row in data:
        if row['method'].startswith('near'):
            groups[row['d'],row['mode'],row['method'],row['budget']].append(row)
    for (d,mode,key,b),rows in groups.items():
        assert len(rows)==len({x['rep'] for x in rows})==len(SEEDS)
        outcome = Counter(x['stop'] for x in rows)
        yield dict(d=d,mode=mode,method=key,budget=b,probes=round(mean(int(x['probes']) for x in rows),4),
                   reused=round(mean(int(x['reused']) for x in rows),4),
                   switched=sum(bool(x['switched_at']) for x in rows),
                   **{k:outcome[k] for k in ('small','waiting','repeated','checking','concentrate','unavailable')})


def main(folder,confirm=False):
    folder.mkdir(exist_ok=False)
    rows = []
    with ProcessPoolExecutor(2) as pool:
        for i,batch in enumerate(pool.map(evaluate,CONFIRM if confirm else SEEDS),1):
            rows.extend(batch)
            if i%25==0:
                print(i,len(rows),flush=True)
    assert len(rows)==(54600 if confirm else 72900)
    save(folder/'pairs.csv',rows)
    save(folder/'delta.csv',contrasts(rows))
    save(folder/'controls.csv',controls(rows))
    for d,ref in ((6,'7'),(10,'random')):
        save(folder/('summary'+str(d)+'.csv'),summarize([r for r in rows if r['d']==d],ref))


if __name__=='__main__':
    main(Path(sys.argv[1]),'--confirm' in sys.argv)
