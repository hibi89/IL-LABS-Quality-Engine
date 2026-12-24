from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.campaign import audit,plan
from quality_engine.campaign_report import export
from quality_engine.local_demo import registered,request
from quality_engine.timeline_fixture import Counter
from quality_engine.transfer import STRATEGIES


class Stateful(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'sequence'
        self.spec,self.adapter = registered('timeline-stale',budget=100)

    def test_atomic_calls_and_replay(self):
        calls = []
        class Counted(Counter):
            def apply(self,*args):
                calls.append(1)
                return super().apply(*args)
        t = replace(self.adapter.workflow,factory=lambda x:Counted(x,stale=True))
        adapter = replace(self.adapter,workflow=t)
        r = audit(self.spec,adapter,self.root,stop_after=6)
        self.assertEqual(r['status'],'PAUSED')
        self.assertEqual(r['next_job']['units'],2)
        self.assertEqual(r['costs']['calls'],5)
        self.assertFalse(calls)
        self.assertEqual(r,audit(self.spec,adapter,self.root,resume=True,stop_after=1))
        for limit in (10,11,13,8,4,8,14,32):
            r = audit(self.spec,adapter,self.root,resume=True,stop_after=limit)
            self.assertEqual(r['costs']['calls'],len(calls)+5)
        self.assertEqual(r['status'],'HOLD')
        self.assertEqual(r['timeline']['calls'],73)
        self.assertEqual(r['counts'],{'PASS':15,'FAIL':4})
        self.assertTrue(r['timeline']['confirmation']['reproduced'])
        self.assertEqual(r['timeline']['minimum']['minimality'],'unknown')
        self.assertEqual(r['costs']['calls'],78)
        self.assertEqual(audit(self.spec,adapter,self.root,resume=True),r)
        self.assertEqual(len(calls),73)
        self.assertTrue((export(self.root,r)/'report.html').exists())

    def test_fixed_counter(self):
        r = audit(*registered('timeline-fixed',budget=100),self.root)
        self.assertEqual(r['counts'],{'PASS':19})
        self.assertTrue(all(x['restored'] for x in r['timeline']['results']))
        self.assertEqual(r['status'],'OBSERVED_PASS')
        self.assertEqual(r['costs']['calls'],46)

    def test_recovery_failure_stops(self):
        class Sticky(Counter):
            def restore(self,state):
                raise RuntimeError('offline')
        t = replace(self.adapter.workflow,factory=lambda x:Sticky(x,stale=False))
        a = replace(self.adapter,workflow=t)
        r = audit(self.spec,a,self.root)
        self.assertEqual(r['reason'],'restore_failed')
        self.assertEqual(r['costs']['calls'],7)
        self.assertTrue(all(x['status']=='NOT_RUN' for x in r['timeline']['results'][1:]))
        self.assertEqual(r['status'],'HOLD')
        self.assertEqual(r,audit(self.spec,a,self.root,resume=True))

    def test_controlled_shortening(self):
        t = replace(self.adapter.workflow,plans={'sample':[
            dict(at=i+10,event=['add',k]) for i,k in enumerate('abc')]},
            oracle=lambda initial,trace:all(x['event'][1]!='b' for x in trace))
        r = audit(self.spec,replace(self.adapter,workflow=t),self.root)
        self.assertEqual(r['timeline']['minimum']['indices'],[1])
        self.assertEqual(r['timeline']['minimum']['minimality'],'shortest_nonempty_subsequence')
        self.assertEqual(r['timeline']['calls'],9)

    def test_invalidation_before_start(self):
        t = self.adapter.workflow
        with self.assertRaises(ValueError):
            plan(self.spec|dict(budget=92),self.adapter)
        for steps in ([],[dict(at=1,event='ok'),dict(at=0,event='bad')],[{}]):
            with self.assertRaises(ValueError):
                plan(self.spec,replace(self.adapter,workflow=replace(t,plans={'demo':steps})))
        audit(self.spec,self.adapter,self.root,stop_after=3)
        changed = replace(t,plans=dict(reversed(list(t.plans.items()))))
        with self.assertRaises(ValueError):
            audit(self.spec,replace(self.adapter,workflow=changed),self.root,resume=True)

    def test_partial_pilot_cost(self):
        profile = dict(shape=[1,0,0,0,0],history=dict(dimension=6,version=1,
                       stats={k:[100,100 if k=='holes' else 0] for k in STRATEGIES}))
        _,original = registered('local-quota')
        adapter = replace(original,profiles=[[profile]],candidate=None,
                          run=lambda i,row:dict(x=0),oracle=None)
        spec = request(policy='sequential10',budget=120) | dict(
            rows=[dict.fromkeys('abcdef',False) for _ in range(4)],count=4,dimension=6,screen=100)
        r = audit(spec,adapter,self.root,stop_after=6)
        self.assertEqual(r['costs']['phases'],{'training':4,'comparison':2})
        r = audit(spec,adapter,self.root,resume=True)
        self.assertEqual(r['costs']['phases']['comparison'],r['decision']['pilot_calls'])
        self.assertEqual(r['costs']['calls'],104)
