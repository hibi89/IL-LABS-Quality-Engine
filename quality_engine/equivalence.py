"""Post-screening, within-block metamorphic tests. Never expose labels to a policy."""
from collections import Counter,defaultdict
from dataclasses import dataclass

from .causes import reduce_case
from .contracts import canonical,digest,require
from .interactions import point


@dataclass(frozen=True)
class Equivalence:
    """Fields whose two values must preserve the WHOLE output, or infer on other fields."""
    declared: tuple = ()
    infer: bool = True
    reserve: int = 0
    # (declared field, ((context field, scalar), ...)) exempts one conjunction.
    exceptions: tuple = ()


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
    spec = dict(declared=sorted(fields),infer=settings.infer,reserve=n,version=1)
    rules = settings.exceptions
    require(type(rules) is tuple and len(rules)<=len(fields),'invalid exception rules')
    if not rules:
        return spec
    patterns = {}
    for entry in rules:
        require(type(entry) is tuple and len(entry)==2,'invalid exception rule')
        target,terms = entry
        require(type(target) is str and target in fields and target not in patterns,
                'declare one exception per equivalent field')
        require(type(terms) is tuple and 1<=len(terms)<=16,'empty or large exception')
        pattern = {}
        for pair in terms:
            require(type(pair) is tuple and len(pair)==2,'expected context and value')
            key,value = pair
            require(type(key) is str and 1<=len(key)<=128 and key!=target and key not in pattern
                    and all(key in row and target in row for row in rows),
                    'exception requires a distinct, shared context field')
            require(type(value) in (bool,int,str,type(None)) and len(canonical(value))<=512,
                    'expected a short string, integer, boolean or null')
            pattern[key] = value
        patterns[target] = pattern
    return dict(spec,version=2,exceptions=patterns)


def _exempt(row, pattern):
    if not pattern:
        return False
    require(pattern.keys()<=row.keys(),'missing exception context')
    return all(canonical(row[k])==canonical(v) for k,v in pattern.items())


def _axis(table,bit,declared,split,contexts=None,pattern=None):
    # Partition whole pairs by input context, with no access to the outcomes.
    matched = [m for m in table if not (m & bit) and (m | bit) in table]
    unpaired = len(table)-2*len(matched)
    exempt = []
    if pattern:
        included = []
        for m in matched:
            left,right = contexts[m],contexts[m|bit]
            require(all(k in left and k in right and canonical(left[k])==canonical(right[k])
                        for k in pattern),'pair has different exception contexts')
            (exempt if _exempt(left,pattern) else included).append(m)
        matched = included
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
                unpaired=unpaired,differences=len(bad),first=mask,
                **({'exempt':sorted(exempt)} if pattern else {}),
                anchor=0 in valid and 0 not in bad,
                folds=sizes,fold_differences=counts)


def inspect(settings,designs,observations,seed):
    """Use screening calls only. One output can contribute to several paired comparisons."""
    if settings is None:
        return None
    blocks,contexts = defaultdict(dict),defaultdict(dict)
    patterns = settings.get('exceptions',{})
    for i,j,m,x,s,y,flags in observations:
        if j is None:
            continue
        require(m not in blocks[j] and i==designs[j]['index'],'inconsistent pair panel')
        blocks[j][m] = (s,digest(y))
        if patterns:
            contexts[j][m] = x
    declared = set(settings['declared'])
    tested,panels = set(),[]
    for j,b in enumerate(designs):
        for k,field in enumerate(b['changes']):
            if field not in declared and not settings['infer']:
                continue
            row = _axis(blocks[j],1<<k,field in declared,(seed,j,k),contexts[j],patterns.get(field))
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
                **({'exempt':sum(len(p.get('exempt',())) for p in panels)} if patterns else {}),
                candidates=sum(p['status']=='CANDIDATE' for p in panels))


def reproduce(report,settings,spec,designs,observations,run):
    """Re-check both endpoints while deleting changes in their common context."""
    if not report or not report['first'] or not settings['reserve']:
        return
    target = report['first']
    i,field = target['index'],target['field']
    req = spec['request']
    anchor = req['rows'][i]
    pattern = settings.get('exceptions',{}).get(field)
    excluded_trials = []
    changes = designs[target['block']]['changes']
    failing = point(anchor,changes,target['masks'][0])
    known = {digest(x):(s,digest(y)) for _,j,_,x,s,y,_ in observations if j==target['block']}
    screened = {digest(x):digest([s,y]) for _,j,_,x,s,y,_ in observations
                if s=='ok' and j==target['block']} if spec['reuse_controls'] else {}
    def negative(x):
        if _exempt(x,pattern):
            return None
        a,b = digest(x),digest({**x,field:changes[field]})
        if a in screened and screened[a]==screened.get(b):
            return dict(index=i,inputs=[a,b],observations=[screened[a],screened[b]])
        return None
    traces = []
    def compare(x):
        if _exempt(x,pattern):
            excluded_trials.append(digest(x))
            return None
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
    if pattern:
        scope['oracle'].append(pattern)
    if target['masks'][0]==0 or _exempt(anchor,pattern):
        # Replay the witness without shrinking across the excluded context.
        values = [compare(failing),compare(failing)]
        changed = sorted(k for k in failing if canonical(failing[k])!=canonical(anchor[k]))
        outcome = dict(case=failing,changes=changed,scope=digest(scope),calls=2,trials=[],
                       reason='reproduced' if all(values) else 'unreproduced',
                       minimality='smallest_within_changes' if all(values) and not changed else 'unknown')
    else:
        outcome = reduce_case(compare,anchor,failing,budget=settings['reserve']//2,scope=scope,
                              _negative=negative if spec['reuse_controls'] else None)
    # An unstable call anywhere in a proof precludes a minimality statement.
    if any(not t['stable'] for t in traces):
        outcome.update(reason='unstable',minimality='unknown')
    if pattern:
        outcome['exempt_trials'] = excluded_trials
        outcome['control_exempt'] = _exempt(anchor,pattern)
    report['calls'] = len(traces)*2
    outcome['pair_attempts'] = outcome.pop('calls')
    outcome['calls'] = report['calls']
    outcome['counterpart'] = {**outcome['case'],field:changes[field]}
    outcome['pairs'] = traces
    report['reproduction'] = outcome
