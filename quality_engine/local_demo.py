"""Reviewed synthetic adapter. No request field can supply code or a module path."""
from hashlib import sha256
from pathlib import Path
import runpy

from . import quota_fixture
from .campaign import Adapter, Candidate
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
