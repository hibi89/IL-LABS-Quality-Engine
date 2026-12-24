"""Post-screening, within-block metamorphic tests. Never expose labels to a policy."""
from collections import Counter,defaultdict
from dataclasses import dataclass

from .causes import reduce_case
from .contracts import digest,require
from .interactions import point


@dataclass(frozen=True)
class Equivalence:
    """Fields whose two values must preserve the WHOLE output, or infer on other fields."""
    declared: tuple = ()
    infer: bool = True
    reserve: int = 0


def describe(settings,rows):
    if settings is None:
        return None
    require(type(settings) is Equivalence,'expected Equivalence')
    fields,n = settings.declared,settings.reserve
    require(type(fields) is tuple and len(fields)<=8 and
            all(type(k) is str and 1<=len(k)<=128 and k in rows[0] for k in fields)
            and len(set(fields))==len(fields),'invalid equivalent fields')
    require(type(settings.infer) is bool and (settings.infer or fields),'no equivalence checks')
    require(type(n) is int and (n==0 or 6<=n<=512 and n%2==0),'reserve paired calls')
    return dict(declared=sorted(fields),infer=settings.infer,reserve=n,version=1)


def _axis(table,bit,declared,split):
    # Partition whole pairs by input context, with no access to the outcomes.
    matched = [m for m in table if not (m & bit) and (m | bit) in table]
    matched.sort(key=lambda m:digest([*split,m]))
    valid = [m for m in matched if table[m][0]==table[m|bit][0]=='ok']
    unavailable = len(matched)-len(valid)
    bad = [m for m in valid if table[m][1]!=table[m|bit][1]]
    folds = [valid[k::3] for k in range(3)]
    sizes = [len(f) for f in folds]
    counts = [len(set(f).intersection(bad)) for f in folds]
    if declared:
        status = 'FAIL' if bad else 'HOLD' if not valid or unavailable else 'CONSISTENT'
    elif unavailable or min(sizes)<4 or 0 not in valid or 0 in bad:
        status = 'HOLD'
    elif len(bad)==1:
        status = 'CANDIDATE'
    elif bad:
        status = 'HOLD'
    else:
        status = 'CONSISTENT'
    mask = min(bad,key=lambda m:(m.bit_count(),m)) if bad else None
    return dict(status=status,source='declared' if declared else 'inferred',
                compared=len(valid),unavailable=unavailable,
                unpaired=len(table)-2*len(matched),differences=len(bad),first=mask,
                anchor=0 in valid and 0 not in bad,
                folds=sizes,fold_differences=counts)


def inspect(settings,designs,observations,seed):
    """Use screening calls only. One output can contribute to several paired comparisons."""
    if settings is None:
        return None
    blocks = defaultdict(dict)
    for i,j,m,x,s,y,flags in observations:
        if j is None:
            continue
        require(m not in blocks[j] and i==designs[j]['index'],'inconsistent pair panel')
        blocks[j][m] = (s,digest(y))
    declared = set(settings['declared'])
    tested,panels = set(),[]
    for j,b in enumerate(designs):
        for k,field in enumerate(b['changes']):
            if field not in declared and not settings['infer']:
                continue
            row = _axis(blocks[j],1<<k,field in declared,(seed,j,k))
            if row['compared']:
                tested.add(field)
            panels.append(dict(block=j,index=b['index'],field=field,bit=1<<k,**row))
    missing = sorted(declared-tested)
    explicit = Counter(p['status'] for p in panels if p['source']=='declared')
    state = ('FAIL' if explicit['FAIL'] else 'HOLD' if missing or explicit['HOLD'] else
             'CONSISTENT' if explicit else 'NOT_REQUESTED')
    targets = [p for p in panels if p['status'] in ('FAIL','CANDIDATE')]
    targets.sort(key=lambda p:(p['source']!='declared',p['block'],p['bit']))
    first = None
    if targets:
        p = targets[0]
        masks = [p['first'],p['first']|p['bit']]
        first = dict(index=p['index'],block=p['block'],field=p['field'],source=p['source'],
                     masks=masks,outputs=[blocks[p['block']][m][1] for m in masks])
    # Detailed observations remain in the original cases and journal, with no copied raw outputs.
    return dict(declared=state,missing=missing,panels=panels,first=first,
                counts=dict(Counter(p['status'] for p in panels)),calls=0,reproduction=None,
                compared=sum(p['compared'] for p in panels),
                candidates=sum(p['status']=='CANDIDATE' for p in panels))


def reproduce(report,settings,spec,designs,observations,run):
    """Re-check both endpoints while deleting changes in their common context."""
    if not report or not report['first'] or not settings['reserve']:
        return
    target = report['first']
    i,field = target['index'],target['field']
    req = spec['request']
    anchor = req['rows'][i]
    changes = designs[target['block']]['changes']
    failing = point(anchor,changes,target['masks'][0])
    known = {digest(x):(s,digest(y)) for _,j,_,x,s,y,_ in observations if j==target['block']}
    screened = {digest(x):digest([s,y]) for _,j,_,x,s,y,_ in observations
                if s=='ok' and j==target['block']} if spec['reuse_controls'] else {}
    def negative(x):
        a,b = digest(x),digest({**x,field:changes[field]})
        if a in screened and screened[a]==screened.get(b):
            return dict(index=i,inputs=[a,b],observations=[screened[a],screened[b]])
        return None
    traces = []
    def compare(x):
        y = {**x,field:changes[field]}
        observed = [run(i,row,'pair_reproduction') for row in (x,y)]
        hashes = [digest(value) for _,value in observed]
        actual = [(digest(row),(s,h)) for row,(s,_),h in zip((x,y),observed,hashes)]
        stable = all(known.setdefault(key,value)==value for key,value in actual)
        available = all(s=='ok' for s,_ in observed)
        traces.append(dict(inputs=[digest(x),digest(y)],outputs=hashes,
                           stable=stable,available=available))
        if stable and available:
            return hashes[0]!=hashes[1]
        return None
    scope = dict(revision=req['revision'],clock=req['clock'],state=req['state'],
                 oracle=[spec['oracle'],target['source'],field,changes[field]])
    if target['masks'][0]==0:
        values = [compare(anchor),compare(anchor)]
        outcome = dict(case=anchor,changes=[],scope=digest(scope),calls=2,trials=[],
                       reason='reproduced' if all(values) else 'unreproduced',
                       minimality='smallest_within_changes' if all(values) else 'unknown')
    else:
        outcome = reduce_case(compare,anchor,failing,budget=settings['reserve']//2,scope=scope,
                              _negative=negative if spec['reuse_controls'] else None)
    # An unstable call anywhere in a proof precludes a minimality statement.
    if any(not t['stable'] for t in traces):
        outcome.update(reason='unstable',minimality='unknown')
    report['calls'] = len(traces)*2
    outcome['pair_attempts'] = outcome.pop('calls')
    outcome['calls'] = report['calls']
    outcome['counterpart'] = {**outcome['case'],field:changes[field]}
    outcome['pairs'] = traces
    report['reproduction'] = outcome
