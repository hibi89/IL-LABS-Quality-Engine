"""Post-hoc 30 percent call reduction check, paired at the seed level."""
from statistics import mean

from quality_engine.contracts import require
from .admission_study import REPS
from .domain_study import MODES,SCOPES,effect,rate


def costs(rows,method='admission',reps=REPS):
    data = {}
    tasks = {}
    for r in rows:
        key = int(r['budget']),r['method']
        if key not in ((336,method),(480,'7')):
            continue
        bucket = r['scope'],r['mode'],int(r['rep'])
        require(tasks.setdefault(bucket,r['task'])==r['task'],'different targets')
        i = (*bucket,r['method'])
        require(i not in data and int(r['initial'])==20 and int(r['paid'])+20==key[0],
                'unexpected trial or cost')
        data[i] = rate(r)
    require(len(data)==2*len(reps)*len(SCOPES)*len(MODES),'incomplete cost series')
    for scope in SCOPES:
        for mode in (*MODES,'pairMean'):
            modes = MODES[1:] if mode=='pairMean' else (mode,)
            def scores(policy):
                return [mean(data[scope,m,k,policy] for m in modes) for k in reps]
            x,y = scores(method),scores('7')
            mean_delta,width = effect([a-b for a,b in zip(x,y,strict=True)])
            yield dict(scope=scope,mode=mode,n=len(reps),short=round(mean(x),5),
                       stage7=round(mean(y),5),delta=mean_delta,half95=width)
