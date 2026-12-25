"""Read-only recomputation of deposited paired studies. No target program is loaded."""
import csv
import gzip
from math import sqrt
from pathlib import Path
from statistics import mean,stdev

from .paired import summarize
from .switch import contrasts,CAPS,MODES,METHODS
from .neighborhood import controls


ROOT = Path(__file__).resolve().parents[1]/'experiments'


def check(condition,message):
    if not condition:
        raise ValueError(message)


def table(path):
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf8',newline='') as stream:
        for row in csv.DictReader(stream):
            check(None not in row and None not in row.values(),'incomplete CSV')
            yield row


def match(path,rows):
    original = list(table(path))
    expected = [{k:'' if v is None else str(v) for k,v in row.items()} for row in rows]
    check(expected==original,'mismatched '+path.name)
    return len(original)


def verify(folder,version):
    check(version in (7,8,9),'unknown study')
    start = 1200+(version-7)*150
    extra = ('sparse4','sparse5','sparseExact') if version>=8 else ()
    modes = MODES+extra+(('sparsePair',) if version==9 else ())
    methods = {7:METHODS,8:('15-hull','15-switch12','near0','near1','near3'),
               9:('15-hull','near3','nearD')}[version]
    groups = {(d,m,b,k):set() for d in (6,10) for m in modes
              for b in CAPS+((800,) if m=='exact' and d==6 else ())
              for k in methods+('7' if d==6 else 'random',)}
    all_rows = []
    for r in table(folder/'pairs.csv.gz'):
        d,m,b,k = int(r['d']),r['mode'],int(r['budget']),r['method']
        rep = int(r['rep'])
        key = d,m,b,k
        check(key in groups and start<=rep<start+150 and rep not in groups[key],
              'unexpected or repeated sample')
        groups[key].add(rep)
        expected = (8 if m=='sparsePair' else 4 if m.startswith('sparse') else
                    40 if m in ('same','double') else 20)
        n = int(r['found'])
        check(0<=n<=int(r['feasible'])==int(r['total'])==expected,'inconsistent denominator')
        check(sum(int(r.get(c,0)) for c in ('positive3','mixed3','mixed4','mixed5','exact'))==n,
              'wrong number of detections')
        for percent,name in ((1,'first'),(80,'at80'),(95,'at95')):
            check(bool(r[name])==(100*n>=percent*expected),'wrong target count')
            check(not r[name] or 20<int(r[name])<=b,'cost outside budget')
        if k.startswith('near'):
            w = d if k=='nearD' else int(k[-1])
            check(0<=int(r['probes'])+int(r['reused'])<=2*w,'incorrect probe count')
        for c in ('rep','d','budget'):
            r[c] = int(r[c])
        all_rows.append(r)
    check(all(len(v)==150 for v in groups.values()),'missing pair')
    match(folder/'delta.csv',contrasts(all_rows))
    if version>=8:
        match(folder/'controls.csv',controls(all_rows))
    else:
        match(folder/'hull.csv',summarize(all_rows,'15-hull'))
    for d,baseline in ((6,'7'),(10,'random')):
        match(folder/('summary'+str(d)+'.csv'),
              summarize([r for r in all_rows if r['d']==d],baseline))
    return len(all_rows),len(groups)


def check_rules(folder):
    raw = list(table(folder/'pairs.csv'))
    index = {(int(r['seed']),r['method']):r for r in raw}
    check(len(index)==len(raw)==450,'missing or repeated experiment')
    samples = range(14000,14150)
    summary = []
    for mode in ('boolean','one','both'):
        group = [index[i,mode] for i in samples]
        calls,changes = [],[]
        for i,r in zip(samples,group):
            ref = index[i,'boolean']
            check(ref['order']==r['order'] and ref['joint']==r['joint'],'inconsistent pair')
            check(17<=int(r['calls'])<=48,'wrong cost')
            check(int(r['confirmed'])==int(r['ab'])+int(r['c'])==1+int(mode=='both'),
                  'wrong predicate count')
            calls.append(int(r['calls']))
            changes.append(int(r['calls'])-int(ref['calls']))
        summary.append(dict(method=mode,n=len(group),mean_calls=round(mean(calls),4),
                            max_calls=max(calls),delta=round(mean(changes),4),
                            half95=round(1.96*stdev(changes)/sqrt(len(changes)),4),
                            **{k:sum(int(r[k]) for r in group) for k in
                               ('ab','c','joint','missed_ab','confirmed')}))
    match(folder/'summary.csv',summary)
    return len(raw),3


if __name__=='__main__':
    for n in (7,8,9):
        name = 'QE15-%03d'%n
        print(name,*verify(ROOT/name,n),flush=True)
    print('QE16-004',*check_rules(ROOT/'QE16-004'))
    from .equivalent import summary
    directory = ROOT/'QE13-004'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE13-004',len(measurements),match(directory/'summary.csv',summary(measurements)))
    from .reuse import summary as costs
    directory = ROOT/'QE16-006'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE16-006',len(measurements),match(directory/'summary.csv',costs(measurements)))
    from .module_changes import rows
    print('QE12-003',match(ROOT/'QE12-003'/'reference.csv',rows()),24)

    from .channel_cost import summary as channel_summary
    directory = ROOT/'QE20-008'
    measurements = list(table(directory/'pairs.csv'))
    print('QE20-008',len(measurements),match(directory/'summary.csv',channel_summary(measurements)))

    from .long_exchange import summary as long_summary
    directory = ROOT/'QE20-009'
    measurements = list(table(directory/'pairs.csv'))
    print('QE20-009',len(measurements),match(directory/'summary.csv',long_summary(measurements)))

    from .repair_grid import summary as repairs
    directory = ROOT/'QE19-003'
    measurements = list(table(directory/'pairs.csv'))
    print('QE19-003',len(measurements),match(directory/'summary.csv',repairs(measurements)))

    from .contrast import summary as contrast_summary
    directory = ROOT/'QE15-010'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE15-010',len(measurements),match(directory/'summary.csv',contrast_summary(measurements)))

    from .exceptions import summary as exceptions_summary
    directory = ROOT/'QE13-005'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE13-005',len(measurements),match(directory/'summary.csv',exceptions_summary(measurements)))

    from .recheck_cost import summary as recheck_cost_summary
    directory = ROOT/'QE19-004'
    measurements = list(table(directory/'pairs.csv'))
    print('QE19-004',len(measurements),match(directory/'summary.csv',recheck_cost_summary(measurements)))

    from .decision_cost import summary as decision_cost_summary
    directory = ROOT/'QE17-007'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE17-007',len(measurements),match(directory/'summary.csv',decision_cost_summary(measurements)))

    from .limits import summary as limits_summary
    directory = ROOT/'QE15-011'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE15-011',len(measurements),match(directory/'summary.csv',limits_summary(measurements)))

    from .ordered_writes import summary as order_summary
    from quality_engine.contracts import read
    directory = ROOT/'QE14-003'
    measurements = list(table(directory/'pairs.csv'))
    traces = read(directory/'traces.json')
    print('QE14-003', len(measurements), match(directory/'summary.csv',
                                              order_summary(measurements, traces)))

    from .reference_study import summary as reference_summary
    directory = ROOT/'QE13-006'
    measurements = list(table(directory/'pairs.csv'))
    print('QE13-006',len(measurements),match(directory/'summary.csv',reference_summary(measurements)))

    from .durable import summary as durable_summary
    directory = ROOT/'QE14-004'
    measurements = list(table(directory/'pairs.csv'))
    print('QE14-004',len(measurements),match(directory/'summary.csv',
                                          durable_summary(measurements,read(directory/'traces.json'))))

    from .window_study import summary as window_summary
    directory = ROOT/'QE17-008'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE17-008',len(measurements),match(directory/'summary.csv',window_summary(measurements)))

    from .census_study import summary as census_summary
    directory = ROOT/'QE15-012'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE15-012',len(measurements),match(directory/'summary.csv',census_summary(measurements)))

    from .overlap import summary as overlap_summary
    directory = ROOT/'QE14-005'
    measurements = list(table(directory/'pairs.csv'))
    print('QE14-005',len(measurements),match(directory/'summary.csv',
                                           overlap_summary(measurements,read(directory/'traces.json'))))

    from .confirmation_study import summary as confirmation_summary
    from .paired_costs import costs
    directory = ROOT/'QE15-013'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE15-013',len(measurements),match(directory/'summary.csv',confirmation_summary(measurements)),
          match(directory/'cost.csv',costs(measurements)))
    del measurements

    from .period_study import summary as period_summary
    directory = ROOT/'QE17-009'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE17-009',len(measurements),match(directory/'summary.csv',period_summary(measurements)))

    from .domain_study import summary as domain_summary
    directory = ROOT/'QE15-014'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE15-014',len(measurements),match(directory/'summary.csv',domain_summary(measurements)))
    del measurements

    from .local_study import summary as local_summary
    directory = ROOT/'QE17-010'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE17-010',len(measurements),match(directory/'summary.csv',local_summary(measurements)))

    from .admission_study import summary as admission_summary,FAMILIES
    from .admission_cost import costs as admission_cost
    for family in FAMILIES:
        directory = ROOT/'QE15-015'/family
        measurements = list(table(directory/'pairs.csv.gz'))
        print('QE15-015',family,len(measurements),match(directory/'summary.csv',admission_summary(measurements)),
              match(directory/'cost.csv',admission_cost(measurements)))
        del measurements

    from .exact_study import summary as exact_summary
    from .replay_periods import compare as reconcile_periods
    directory = ROOT/'QE17-011'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE17-011',len(measurements),match(directory/'summary.csv',exact_summary(measurements)),
          match(directory/'replay.csv',reconcile_periods()))

    from .scope_study import summary as scope_summary
    directory = ROOT/'QE17-012'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE17-012',len(measurements),match(directory/'summary.csv',scope_summary(measurements)))

    from .quantity_study import summary as quantity_summary
    directory = ROOT/'QE13-008'
    measurements = list(table(directory/'pairs.csv.gz'))
    print('QE13-008',len(measurements),match(directory/'summary.csv',quantity_summary(measurements)))

    from .pair_domain import FAMILIES as PAIR_FAMILIES,summary as projected_summary,reduced
    from .replay_admission import reference as original_rankings
    directory = ROOT/'QE15-016'
    print('QE15-016','legacy',match(directory/'replay.csv',original_rankings()))
    for family in PAIR_FAMILIES:
        source = directory/family
        measurements = list(table(source/'pairs.csv.gz'))
        print('QE15-016',family,len(measurements),
              match(source/'summary.csv',projected_summary(measurements,family=family)),
              match(source/'cost.csv',reduced(measurements)))
        del measurements

    from .publication_study import summary as publication_summary
    from quality_engine.publication import Publication
    directory = ROOT/'QE14-006'
    measurements = list(table(directory/'pairs.csv.gz'))
    report = Publication(read(directory/'plan.json')).review(read(directory/'readback.json'))
    check(report['status']=='FAIL' and report['failures']==['copy_mismatch'],'changed history example')
    print('QE14-006',len(measurements),match(directory/'summary.csv',publication_summary(measurements)))
