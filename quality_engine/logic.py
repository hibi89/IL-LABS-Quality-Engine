"""Bounded Korean event extraction and evidence checks. No dynamic code or model calls."""
from datetime import date
from itertools import combinations
import re

from .context import ContextModel, clean
from .contracts import canonical

_DAY = r'\d{4}-\d\d-\d\d'
_DATE = re.compile(_DAY + r'|\d+일\s*(?:후|전|이내)|오늘|내일|어제|현재|과거|이후|이전|[가-힣]+일보다\s*(?:늦은|이른|앞선)')
_COND = re.compile(r'^(.{1,100}?(?:경우에만|경우|일 때만|을 때|일 때|으면|라면|하면|되면|에 한해|범위에서|조건에서|조건에 따라|에 한하여))[, ]+')
_CAUSE = re.compile(r'\s*(?:때문에|으로 인해|로 인해|이므로|으므로|하므로|해서)\s+')
_NEG = re.compile(r'하지\s*않|되지\s*않|하지\s*못|안\s+\w+|아니다|아닙|없습니다')
_PRED = re.compile(r'([가-힣a-z0-9]+?)(?:했습니다|하였습니다|합니다|됩니다|되었습니다|됐습니다|했어요|했다|한다|하다|하고|하지|하세요|된다|됐다)$')


def frame(text):
    s = clean(text).strip(' .!?')
    times = _DATE.findall(s)
    m = _COND.match(s)
    condition = m[1] if m else None
    if m:
        s = s[m.end():]
    s = _DATE.sub(' ',s)
    s = re.sub(r'(^|\s)(?:에|부터|까지)(?=\s|$)', ' ',s)
    s = re.sub(r'\s+', ' ',s).strip()
    # Do not turn conjunctions, adverbs or common participles into actors.
    def noun(particle):
        for token in reversed(s.strip(' ,').split()):
            token=token.strip(' ,')
            if token in {'늦은','높은','낮은','작은','넓은','좋은','또는','같은','다른','많은','찾은','없이','같이','함께','혹은','및','이미',
                         '모든','어떤','이후','단지','이런','그런','다만','만일','바로','따라서'}:
                continue
            if re.search(r'(?:되는|하는|있는|없는|않는|받은|얻은|라는|이라는|지는|했을|않을|있을|없을)$',token):
                continue
            m=re.fullmatch(r'([\w-]+?)(?:'+particle+r')',token)
            if m:
                return m[1]
        return None
    subject=noun('께서|이|가|은|는')
    target=noun('을|를')
    negative = bool(_NEG.search(s))
    end = re.sub(r'하지 (?:않았습니다|않는다|않습니다|못했습니다)$','하다',s)
    end = re.sub(r'되지 (?:않았습니다|않는다|않습니다)$','하다',end)
    pred = _PRED.search(end)
    action = pred[1] if pred else None
    if not action:
        found = re.search(r'(바뀌|변경|동일|같|다르|다릅|있|없|필요|가능|겹칩)[가-힣]*$',s)
        if found:
            action = found[1]
    if action is None and s.endswith('세요'):
        token=s.split()[-1]
        action=token[:-2] or None
    if s.endswith('입니다') and not action:
        action='이다'
    return dict(subject=subject, action=action,
                condition=condition, target=target,
                time=times, negative=negative)


def _signature(event):
    return tuple(event[k] for k in ('subject','action','target','condition','negative'))


def extract(text):
    clauses = []
    edges = []
    for sentence in re.split(r'[.!?。\n]+',clean(text)):
        if not sentence.strip():
            continue
        pair = _CAUSE.split(sentence,maxsplit=1)
        if len(pair)==2 and all(part.strip() for part in pair):
            left = pair[0].strip()
            # Nominalised event or contracted predicate.
            if re.search(r'(했기|하기|되었기|되기)$',left):
                left = re.sub(r'(했기|하기|되었기|되기)$','하다',left)
            elif re.search(r'(?:해서|하므로)\s+',sentence):
                left += '하다'
            edges.append((len(clauses),len(clauses)+1))
            clauses.extend([frame(left),frame(pair[1])])
        else:
            parts=re.split(r'(?<=같고)\s+|(?<=다르고)\s+|(?<=했지만)\s+',sentence)
            clauses.extend(frame(part) for part in parts)
    return clauses, edges


def _day(event):
    if event['condition'] and _DATE.search(event['condition']):
        return None
    if len(event['time'])==1:
        try:
            return date.fromisoformat(event['time'][0])
        except ValueError:
            pass
    return None


def analyze(text, evidence=None):
    """Compare with an optional trusted account of the same event, never a nearest neighbour."""
    events,edges=extract(text)
    signals=set()
    causal=[]
    ref,links=extract(evidence) if evidence else ([],[])
    for i,j in edges:
        left,right=events[i],events[j]
        x,y=_day(left),_day(right)
        status='unverified'
        if x and y and x>y:
            signals.add('cause_after_effect')
            status='time_conflict'
        elif all(v['action'] and (v['subject'] or v['target']) for v in (left,right)):
            pair=(_signature(left),_signature(right))
            known={(_signature(ref[a]),_signature(ref[b])) for a,b in links}
            if pair in known:
                status='reported_in_evidence'
            elif pair[::-1] in known:
                status='reverse_claim'
                signals.add('reversed_link')
        causal.append(dict(source=i,effect=j,status=status))
    if len(events)<=64:
        for x,y in combinations(events,2):
            if x['action'] and x['subject'] and x['target'] and (
                _signature(x)[:-1]==_signature(y)[:-1] and x['time']==y['time']
                and x['negative']!=y['negative']):
                signals.add('incompatible_polarity')
    if len(events)==len(ref)==1:
        a,b=events[0],ref[0]
        slots=['subject','action','target','time','condition']
        common=[k for k in slots if a[k] and b[k] and a[k]==b[k]]
        if len(common)>=2 and ('action' in common or 'target' in common):
            for k in slots:
                if a[k] and b[k] and a[k]!=b[k]:
                    signals.add(k+'_difference')
            if b['condition'] and not a['condition']:
                signals.add('condition_omitted')
            if a['negative']!=b['negative']:
                signals.add('polarity_difference')
    return dict(events=events,causal=causal,signals=sorted(signals))


# Generic vocabulary for comparing aligned records. No schema or outcome IDs.
_WORDS = {
    'number':('번호','넘버'), 'text':('본문','내용','문구','텍스트'),
    'title':('제목','표제'), 'price':('가격','단가'), 'date':('날짜','일자'),
    'name':('이름','명칭'), 'amount':('금액','액수'), 'quantity':('수량','개수'),
    'value':('수치','값'), 'size':('크기','사이즈'), 'color':('색상','색깔'),
    'address':('주소',), 'time':('시간',), 'weight':('무게','중량'),
}
_STATE = re.compile(r'변경이 없|변경되지 않|바뀌지 않|그대로|유지|같|동일|일치|바뀌|바뀐|변경|수정|달라|다르|다릅|차이')
_SAME = re.compile(r'변경이 없|변경되지 않|바뀌지 않|그대로|유지|같|동일|일치')


def paired_claims(row,text):
    # Use only one unambiguous pair of singleton snapshots sharing named attributes.
    candidates=[]
    for k,v in row.items():
        if isinstance(v,list) and len(v)==1:
            v=v[0]
        if isinstance(v,dict) and len(v)<=128:
            candidates.append((k,v))
            if len(candidates)>16:
                return []
    pairs=[]
    for (p,a),(q,b) in combinations(candidates,2):
        shared=sorted(set(a)&set(b))
        if len(shared)<2 or len(shared)<.8*max(len(a),len(b)):
            continue
        facts={}
        for k in shared:
            if type(a[k]) not in (int,float,str) or type(a[k])!=type(b[k]):
                continue
            for word in _WORDS.get(k,(k,) if re.fullmatch('[가-힣]{2,}',k) else ()):
                facts[word]=(k,a[k]!=b[k])
        if facts:
            pairs.append((p,q,facts))
    if len(pairs)!=1:
        return []
    p,q,facts=pairs[0]
    checks=[]
    for sentence in re.split(r'[.!?。]',clean(text)):
        start=0
        for m in _STATE.finditer(sentence):
            span=sentence[start:m.start()]
            start=m.end()
            fields=sorted({v for word,v in facts.items() if word in span})
            if not fields:
                continue
            changed=not _SAME.match(m[0])
            if '또는' in span or '혹은' in span:
                continue  # unknown disjuncts cannot establish a contradiction
            for k,v in fields:
                checks.append(dict(pair=[p,q],field=k,claimed_change=changed,observed_change=v))
    return checks


class LogicModel(ContextModel):
    def inspect(self,row):
        r=super().inspect(row)
        r['stage3']=r['alerts'][:]
        r['logic']={}
        for k in self.languages:
            text=row.get(k)
            info=analyze(text)
            info['comparisons']=paired_claims(row,text)
            for check in info['comparisons']:
                if check['claimed_change']!=check['observed_change']:
                    info['signals'].append('attribute:'+check['field'])
            r['logic'][k]=info
            r['alerts'].extend('logic:'+k+':'+s for s in sorted(set(info['signals'])))
        return r


def intervene(run, baseline, variant):
    """ABBA experiment on a trusted local callable. No commands taken from data."""
    from copy import deepcopy
    if not isinstance(baseline,dict) or not isinstance(variant,dict) or baseline.keys()!=variant.keys():
        raise ValueError('use aligned inputs')
    keys=[k for k in baseline if canonical(baseline[k])!=canonical(variant[k])]
    if len(keys)!=1 or any(isinstance(x[keys[0]],(dict,list)) for x in (baseline,variant)):
        raise ValueError('change one input only')
    results=[deepcopy(run(deepcopy(x))) for x in (baseline,variant,variant,baseline)]
    if not all(isinstance(y,dict) for y in results):
        raise ValueError('expected object outputs')
    absent=object()
    def value(d,k):
        return canonical(d[k]) if k in d else absent
    report={'input':keys[0],'effect':[],'unchanged':[],'unstable':[]}
    for k in sorted(set().union(*results)):
        a,b,c,d=[value(x,k) for x in results]
        group='unstable' if a!=d or b!=c else ('unchanged' if a==b else 'effect')
        report[group].append(k)
    return report


def check_link(report, source, outcome):
    """Evaluate a claim of sensitivity for this intervention, never universal cause."""
    if source != report['input']:
        return 'not_tested'
    if outcome in report['effect']:
        return 'observed_change'
    if outcome in report['unchanged']:
        return 'no_change_in_trial'
    if outcome in report['unstable']:
        return 'unstable'
    return 'not_tested'
