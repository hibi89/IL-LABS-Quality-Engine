"""Advisory, offline language checks learned from independent clean records."""
from collections import Counter
from math import sqrt, log
import re
from statistics import median
from unicodedata import normalize

from .discover import audit, discover


def clean(s):
    if not isinstance(s, str) or len(s) > 4096:
        return ''
    return ' '.join(normalize('NFKC', s).casefold().split())


def terms(s):
    return re.findall(r'[가-힣]+|[a-z]+|[0-9]+', s)


# General lexical relations, independent of the data columns and outcomes.
_STEMS = (
    ('same', '동일|일치|같|똑같|equal|same|identical'),
    ('different', '다르|다릅|다른|달라|차이|상이|different|unequal'),
    ('change', '변경|바뀌|바꾸|바뀐|수정|changed|modified'),
    ('all', '모두|모든|전부|전체|all|every'),
    ('partial', '일부|하나만|부분만|some|subset'),
    ('allow', '허용|가능|허가|allowed|permitted'),
    ('deny', '불가|거부|금지|denied|forbidden'),
    ('absence', '없|부재|미존재|missing|absent|without'),
    ('presence', '있|존재|present|exists'),
    ('increase', '증가|상승|늘어|increased'),
    ('decrease', '감소|하락|줄어|decreased'),
)
_OPPOSITES = [('same','different'), ('allow','deny'), ('absence','presence'),
              ('increase','decrease'), ('all','partial')]
_NEG = re.compile(r'지\s*않|아니|아닙|아닌|못했|않았|틀렸|옳지|\b(?:not|never|false|wrong)\b')


def concepts(s):
    return {name for term in terms(s) for name, pattern in _STEMS
            if re.match('(?:'+pattern+')', term)}


def features(s):
    items = set()
    for term in terms(s):
        # Korean endings otherwise make unrelated formal sentences look similar.
        stem = re.sub(r'(?:했습니다|하였습니다|합니다|됩니다|입니다|습니다|하세요|에서|으로|에게|에는|까지)$','',term)
        if len(stem) >= 3:
            stem = re.sub(r'[의은는이가을를와과도만]$','',stem)
        term = stem
        items.update(term[i:i+2] for i in range(len(term)-1))
        if len(term) > 1:
            items.add('='+term)
    return items | {'#'+v for v in concepts(s)}


def context(row, target):
    """Use recurring categories and list shapes, never the candidate text itself."""
    values = set()
    def visit(d, path):
        for k,v in d.items():
            if k == target:
                continue
            p = path+(k,)
            if isinstance(v, list):
                values.add((p, 'count', min(3,len(v))))
            elif isinstance(v, dict) and len(path) < 2:
                visit(v, p)
            elif isinstance(v, (bool, str)) and 0 < len(str(v)) <= 48:
                values.add((p,'value',str(v)))
    visit(row, ())
    return values


def cosine(a,b,w):
    return sum(w.get(t,1) for t in sorted(a & b)) / sqrt(
        max(1,sum(w.get(t,1) for t in sorted(a))) *
        max(1,sum(w.get(t,1) for t in sorted(b))))


def contrast(a,b):
    if bool(_NEG.search(a)) != bool(_NEG.search(b)):
        return 'negation'
    x,y = concepts(a),concepts(b)
    if any((p in x-y and q in y-x) or (q in x-y and p in y-x) for p,q in _OPPOSITES):
        return 'opposite'
    if ('absence' in x) != ('absence' in y) and cosine(features(a),features(b),{}) >= .6:
        return 'existence_change'
    numbers = lambda s: re.findall(r'[-+]?\d+(?:\.\d+)?',s)
    if numbers(a) and numbers(b) and numbers(a)!=numbers(b):
        return 'number'
    return ''


class Language:
    def __init__(self, rows, key):
        self.key = key
        samples = [(clean(r[key]), context(r,key)) for r in rows if clean(r.get(key))]
        count = Counter(t for _,ctx in samples for t in ctx)
        self.keep = {t for t,n in count.items() if 2 <= n < len(samples)}
        df = Counter(t for text,_ in samples for t in features(text))
        self.weights = {t:1+log((1+len(samples))/(1+n)) for t,n in df.items()}
        self.refs = [(s,features(s),ctx & self.keep) for s,ctx in samples]
        self.length = median(len(terms(s)) for s,_,_ in self.refs)
        self.closed = sum(s.endswith(('.', '!', '?', '。')) for s,_,_ in self.refs) / len(samples)

    def inspect(self,row):
        text = clean(row.get(self.key))
        if not text:
            return dict(signal='missing_or_invalid')
        vec, ctx = features(text), context(row,self.key) & self.keep
        scores = [(cosine(vec,f,self.weights),cosine(ctx,c,{}),s) for s,f,c in self.refs]
        best, fit, nearest = max(scores)
        top = max(c for _,c,_ in scores)
        local = [(v,c,s) for v,c,s in scores if c >= .65 and c >= top-.04]
        result = dict(similarity=round(best,4), context=round(fit,4), support=len(local))
        signal = ''
        if local and best >= .75 and top-fit > .1 and max(v for v,_,_ in local) < best-.18 and any(
                score >= .85 and ref != nearest and cosine(features(ref),features(nearest),self.weights) < .45
                for _,score,ref in local):
            signal = 'context_conflict'
        elif local and best >= .60 and top-fit >= .3 and max(v for v,_,_ in local) < best-.18:
            signal = 'context_conflict'
        elif local:
            v,c,s = max(local)
            if v >= .35 and v >= best-.12 and text != s:
                signal = contrast(s,text)
        if not signal and self.closed >= .95 and not text.endswith(('.', '!', '?', '。')) and (
                len(terms(text)) < self.length*.65 and best < .35):
            signal = 'fragment'
        if not signal and best < .08 and not (vec & {w for w in self.weights if w.startswith('#')}):
            signal = 'low_overlap'
        result['signal'] = signal
        return result


class ContextModel:
    def __init__(self, training):
        if not isinstance(training,(list,tuple)) or len(training)>1000:
            raise ValueError('use at most 1000 reference rows')
        self.rules = discover(training)
        self.languages = {}
        for key in sorted({k for r in training for k in r}):
            texts = [clean(r.get(key)) for r in training if r.get(key) is not None]
            if (len(texts) >= 6 and len(texts) >= len(training)*.8 and
                    median(len(s.split()) for s in texts) >= 3 and
                    median(len(terms(s)) for s in texts) >= 3):
                if len(self.languages) >= 8:
                    raise ValueError('split into at most eight prose columns')
                self.languages[key] = Language(training,key)
        # Do not require a literal wording match in either direction.
        self.kept = [i for i,r in enumerate(self.rules) if
                     r.kind != 'mapping' or not self.languages.keys() & set(r.fields)]

    def inspect(self,row):
        raw = audit(self.rules,row)
        detail = {k:v.inspect(row) for k,v in self.languages.items()}
        hits = ['rule:'+str(i) for i in raw['alerts'] if i in self.kept]
        hits += ['text:'+k+':'+v['signal'] for k,v in detail.items() if v['signal']]
        return dict(alerts=hits, raw_checked=raw['checked'], previous=raw['alerts'], language=detail)
