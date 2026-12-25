"""Reviewed synthetic adapter. No request field can supply code or a module path."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import runpy

from . import quota_fixture
from .campaign import Adapter, Candidate, Violations
from .contracts import canonical, require
from .repair import boundaries, validate_suite


def request(seed=812, policy='legacy7', budget=64):
    return dict(schema=1,run_id='quota-demo',adapter='local-quota',revision='synthetic-v1',
                policy=policy,seed=seed,dimension=4,count=2,rows=[dict.fromkeys('abcd',False)
                for _ in range(2)],clock=0,state='empty',budget=budget,screen=32)


def fixture():
    path = Path(quota_fixture.__file__)
    raw = path.read_bytes()
    source = raw.decode('utf8')
    edit, = boundaries(source)
    cases = [
        dict(id='boundary',role='trigger',input=dict(a=True,b=True,c=True,d=False),expect={'allowed':True}),
        dict(id='empty',role='regression',input=dict.fromkeys('abcd',False),expect={'allowed':True}),
        dict(id='overflow',role='invariant',input=dict(a=False,b=False,c=False,d=True),expect={'allowed':False})]
    change = edit['source'].encode('utf8')
    def runner(copy,row):
        require(copy.read_bytes() in (raw,change),'unknown fixture')
        return runpy.run_path(str(copy))['quote'](row)
    candidate = Candidate(path,sha256(raw).hexdigest(),change,cases,validate_suite(cases),runner)
    def judge(i,row,y):
        # a/b/c each use one seat, d requests a group of four.
        return canonical(y)==canonical({'allowed':not row['d']})
    events = (dict(function='quota.demand',reads=['input:'+x for x in 'abcd'],writes=[]),
              dict(function='quota.quote',reads=[],writes=['output:allowed']))
    return Adapter('local-quota','v1','inclusive-v1',lambda i,row:quota_fixture.quote(row),
                   judge,{'quota':source},events,candidate,family='quota')

def quota_candidate(flip=None, *, recheck=True):
    """A reviewed local correction, optionally with one synthetic input regression."""
    a = fixture()
    c = a.candidate
    if flip is not None:
        require(type(flip) is int and 0<=flip<16,'invalid synthetic point')
        old = b'demand(row) <= 3'
        require(c.change.count(old)==1,'unexpected synthetic source')
        expression = b"(demand(row) <= 3) != (sum(1<<i for i,k in enumerate('abcd') if row[k]) == %d)" % flip
        changed = c.change.replace(old,expression)
        original = c.path.read_bytes()
        def runner(copy,row):
            require(copy.read_bytes() in (original,changed),'unknown local example')
            return runpy.run_path(str(copy))['quote'](row)
        c = replace(c,change=changed,runner=runner)
    return replace(a,candidate=replace(c,recheck=recheck))


def registered(name,seed=812,policy='legacy7',budget=64):
    """Fixed local fixture registry. Requests are data only."""
    if name=='local-quota':
        return request(seed,policy,budget),fixture()
    if name in ('quota-recheck','quota-regression','quota-overlap','quota-stop'):
        spec = request(seed,policy,budget) | dict(adapter=name,run_id=name,
            count=1,rows=[dict.fromkeys('abcd',False)],screen=16)
        a = quota_candidate(1 if name in ('quota-regression','quota-stop') else None)
        if name in ('quota-overlap','quota-stop'):
            a = replace(a,candidate=replace(a.candidate,reuse_fixed=True,stop_on_regression=True))
        return spec,replace(a,name=name)
    if name in ('pair-declared','pair-inferred','pair-reuse','pair-except'):
        from .equivalence import Equivalence
        spec = request(seed,policy,budget) | dict(adapter=name,run_id='pair-demo',dimension=6,
            count=1,rows=[dict.fromkeys([*'abcde','reverse'],False)],screen=64)
        def total(i,row):
            items = [1<<k for k,key in enumerate('abcde') if row[key]]
            if row['reverse']:
                items.reverse()
            # Synthetic order-dependent error. No value labels are sent to the planner.
            # A documented discount applies only to all five items in reverse order.
            discount = int(name=='pair-except' and row['reverse'] and len(items)==5)
            return {'receipt':{'total':sum(items)+int(items==[4,1])-discount}}
        known = name in ('pair-declared','pair-except')
        exceptions = (('reverse',tuple((k,True) for k in 'abcde')),) if name=='pair-except' else ()
        checks = Equivalence(('reverse',) if known else (),infer=not known,reserve=24,
                             exceptions=exceptions)
        return spec,Adapter(name,'order-v1','permutation-v1' if known else 'unspecified',
                            total,pairs=checks,reuse_controls=name=='pair-reuse')
    if name in ('review-revision','review-renewed','review-unmarked','review-monitor','review-resampled'):
        from .review_fixture import current_example
        return current_example(name,seed,policy,budget)
    if name in ('review-local','review-partial','review-delayed'):
        from .review_fixture import local_example
        return local_example(name,seed,policy,budget)
    if name in ('review-return','review-novel','review-after'):
        from .review_fixture import period_example
        return period_example(name,seed,policy,budget)
    if name in ('review-shift','review-late','review-expired'):
        from .review_fixture import window_example
        return window_example(name,seed,policy,budget)
    if name=='review-study':
        from .review_fixture import example
        return example(seed,policy,budget)
    if name=='rule-pair':
        spec = request(seed,policy,budget) | dict(adapter=name,run_id='rules-demo',
            count=1,rows=[dict.fromkeys('abcd',False)],screen=16)
        def indicators(i,row):
            return dict(first=row['a'] and row['b'],second=row['c'])
        def correct(i,row,y):
            failed = [code for code,k in [('AB','first'),('C','second')] if y[k]]
            return Violations(*failed) if failed else True
        return spec,Adapter(name,'sample1','both',indicators,correct,reproduce_limit=2)
    if name in ('timeline-stale','timeline-fixed'):
        from .timeline_fixture import example
        return example(name,seed,policy,budget)
    require(name in ('integer-study','integer-checked'),'unknown local example')
    spec = request(seed,policy,budget) | dict(adapter=name,run_id='numeric-demo',dimension=2,
            count=1,rows=[dict(units=10,extra=False)],screen=4)
    def run(i,row):
        n = row['units']
        return dict(total=2*n+int(n==18))
    def judge(i,row,output):
        return output['total']==row['units']*2
    checked = name=='integer-checked'
    adapter = Adapter(name,'v1','double-v1' if checked else 'unspecified',run,
                      oracle=judge if checked else None,family='counter',numeric_axes=1)
    return spec,adapter
