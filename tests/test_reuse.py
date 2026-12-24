from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.campaign import Adapter,audit,plan
from quality_engine.campaign_report import render,export
from quality_engine.explore import Rejected
from quality_engine.local_demo import fixture,request,registered
from quality_engine.receipt import verify_run


class Controls(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_quota_all_pairs_and_real_repair(self):
        calls = []
        base = fixture()
        def tracking(i,x):
            calls.append(('active',i,x))
            return base.run(i,x)
        def verify(path,x):
            calls.append(('copy',x))
            return base.candidate.runner(path,x)
        a = replace(base,run=tracking,reuse_controls=True,
                    candidate=replace(base.candidate,runner=verify))
        dest = self.folder/'replay'
        r = audit(request(),a,dest,stop_after=36)
        self.assertEqual(r['status'],'PAUSED')
        self.assertEqual(len(calls),36)
        with self.assertRaises(ValueError):
            audit(request(),replace(a,reuse_controls=False),dest,resume=True)
        r = audit(request(),a,dest,resume=True)
        self.assertEqual(r['repair']['status'],'VERIFIED_CANDIDATE')
        self.assertEqual(sum(c[0]=='copy' for c in calls),12)
        self.assertEqual(r['minimum']['changes'],['a','b','c'])
        self.assertEqual(r['minimum']['minimality'],'smallest_within_changes')
        self.assertEqual(len(r['minimum']['reused']),6)
        self.assertEqual([x['phase'] for x in r['minimum']['trials']],['control','original','replay'])
        self.assertIn('부분집합 6개',render(r))
        self.assertEqual(r,audit(request(),a,dest,resume=True))
        export(dest,r)
        self.assertEqual(len(calls),49)
        self.assertEqual(verify_run(dest)['calls'],49)
        with self.assertRaises(ValueError):
            plan(request(),replace(a,reuse_controls=1))

    def test_foreign_row_rejected_or_incomplete_cannot_fill_gap(self):
        spec = request()|dict(adapter='manual',dimension=2,count=2,screen=8,budget=20,
                            rows=[dict(a=False,b=False) for _ in range(2)])
        def run(i,x):
            if i==0 and x['a'] and not x['b']:
                raise Rejected()
            return {'valid':i!=0 or not (x['a'] and x['b'])}
        a = Adapter('manual','v1','v2',run,lambda i,x,y:y['valid'],reuse_controls=True)
        report = audit(spec,a,self.folder/'scoped')
        outcome = report['minimum']
        self.assertEqual(outcome['changes'],['a','b'])
        self.assertEqual(outcome['reason'],'reproduced')
        self.assertEqual(outcome['minimality'],'unknown')
        self.assertEqual([r['changes'] for r in outcome['reused']],[['b']])
        self.assertEqual(outcome['reused'][0]['evidence']['index'],0)
        self.assertEqual(outcome['trials'][2]['observed'],None)
        self.assertEqual(outcome['calls'],4)

    def test_two_ended_evidence_and_minimum_on_tight_budget(self):
        req,a = registered('pair-reuse',812,'legacy7',96)
        a = replace(a,pairs=replace(a.pairs,reserve=6))
        old = audit(req,replace(a,reuse_controls=False),self.folder/'old')
        fresh = audit(req,a,self.folder/'fresh')
        self.assertEqual(old['cases'],fresh['cases'])
        self.assertEqual(old['pairs']['reproduction']['minimality'],'unknown')
        p = fresh['pairs']['reproduction']
        self.assertEqual(p['minimality'],'smallest_within_changes')
        self.assertEqual(p['changes'],['a','c'])
        self.assertEqual(p['calls'],6)
        self.assertEqual([row['changes'] for row in p['reused']],[['a'],['c']])
        self.assertIn('입력 4건',render(fresh))
        known = {row['input_id']:row['observation_id'] for row in fresh['cases']}
        for row in p['reused']:
            ids = row['evidence']['inputs']
            self.assertEqual(len(set(ids)),2)
            self.assertEqual([known[key] for key in ids],row['evidence']['observations'])
            self.assertEqual(known[ids[0]],known[ids[1]])
        # Identical prior inputs are not a substitute for the two endpoints of a replay.
        self.assertEqual(len(p['pairs']),3)
        self.assertEqual(p['pairs'][1],p['pairs'][2])

    def test_unstable_replayed_failure_remains_held(self):
        req,a = registered('pair-reuse',812,'legacy7',96)
        called = []
        def unstable(i,row):
            called.append(1)
            return a.run(i,row) if len(called)<71 else {'receipt':{'total':0}}
        r = audit(req,replace(a,run=unstable),self.folder/'unstable')
        self.assertEqual(len(called),71)
        self.assertEqual(r['pairs']['reproduction']['reason'],'unstable')
        self.assertEqual(r['pairs']['reproduction']['minimality'],'unknown')
        self.assertEqual(r['status'],'HOLD')
