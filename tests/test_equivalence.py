from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.campaign import audit,plan
from quality_engine.campaign_report import export,render
from quality_engine.equivalence import Equivalence,describe,inspect
from quality_engine.explore import Rejected
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run
from examples.equivalent import study


class PairChecks(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.spec,self.a = registered('pair-inferred',812,'legacy7',96)
        self.rule = Equivalence(('reverse',),False,24)

    def test_inferred_pair_and_half_pair_resume(self):
        calls = []
        def track(i,x):
            calls.append(x)
            return self.a.run(i,x)
        a = replace(self.a,run=track)
        root = self.folder/'unlabelled'
        paused = audit(self.spec,a,root,stop_after=66)
        self.assertEqual(paused['next_job']['phase'],'pair_reproduction')
        export(root,paused)
        self.assertEqual(verify_run(root)['calls'],66)
        with self.assertRaises(ValueError):
            audit(self.spec,replace(a,pairs=self.rule),root,resume=True)
        final = audit(self.spec,a,root,resume=True)
        self.assertEqual(final['counts'],{'UNASSESSED':64})
        self.assertEqual(final['status'],'HOLD')
        report = final['pairs']
        self.assertEqual(report['counts'],{'HOLD':5,'CANDIDATE':1})
        self.assertEqual(report['declared'],'NOT_REQUESTED')
        self.assertEqual(report['compared'],192)
        evidence = next(p for p in report['panels'] if p['field']=='reverse')
        self.assertEqual(evidence['folds'],[11,11,10])
        self.assertEqual(sum(evidence['fold_differences']),1)
        self.assertEqual(report['calls'],10)
        proof = report['reproduction']
        self.assertEqual(proof['calls'],10)
        self.assertEqual(proof['pair_attempts'],5)
        self.assertEqual(proof['reason'],'reproduced')
        self.assertEqual(proof['minimality'],'smallest_within_changes')
        self.assertEqual(proof['changes'],['a','c'])
        self.assertFalse(proof['case']['reverse'])
        self.assertTrue(proof['counterpart']['reverse'])
        self.assertEqual(proof['pairs'][-1]['outputs'],report['first']['outputs'])
        export(root,final)
        self.assertIn('추정한 관계',render(final))
        self.assertEqual(final,audit(self.spec,a,root,resume=True))
        self.assertEqual(verify_run(root)['calls'],len(calls))
        self.assertEqual(len(calls),75)

    def test_declaration_is_independent_of_individual_verdict(self):
        a = replace(self.a,oracle=lambda *args:True)
        inferred = audit(self.spec,a,self.folder/'inferred')
        declared = audit(self.spec,replace(a,pairs=self.rule),self.folder/'declared')
        baseline = audit(self.spec,replace(a,pairs=None),self.folder/'base')
        self.assertEqual(inferred['cases'],baseline['cases'])
        self.assertEqual(inferred['cases'],declared['cases'])
        self.assertEqual(inferred['status'],baseline['status'])
        self.assertEqual(inferred['status'],'OBSERVED_PASS')
        self.assertEqual(declared['status'],'HOLD')
        self.assertEqual(declared['counts'],{'PASS':64})
        self.assertEqual(declared['pairs']['declared'],'FAIL')
        self.assertIn('명시한 관계',render(declared))
        self.assertEqual(declared['pairs']['compared'],32)
        self.assertEqual(declared['pairs']['candidates'],0)
        self.assertEqual(declared['pairs']['first']['source'],'declared')

    def test_anchor_violation_and_budget_floor(self):
        a = replace(self.a,pairs=replace(self.rule,reserve=6),
                    run=lambda i,x:{'result':1 if x['reverse'] else True})
        r = audit(self.spec,a,self.folder/'anchor')
        self.assertEqual(r['pairs']['declared'],'FAIL')
        proof = r['pairs']['reproduction']
        self.assertEqual(proof['changes'],[])
        self.assertEqual(proof['calls'],4)
        self.assertEqual(proof['reason'],'reproduced')
        self.assertEqual(r['pairs']['panels'][0]['differences'],32)
        with self.assertRaises(ValueError):
            plan(self.spec|dict(budget=73),a)
        r = audit(self.spec|dict(budget=74),replace(self.a,pairs=a.pairs),self.folder/'small')
        self.assertEqual(r['pairs']['reproduction']['minimality'],'unknown')
        self.assertLessEqual(r['costs']['calls'],74)

    def test_unavailable_and_unselected_not_a_pass(self):
        a = replace(self.a,pairs=self.rule,oracle=lambda *args:True)
        def reject(i,x):
            if x['reverse']:
                raise Rejected()
            return self.a.run(i,x)
        r = audit(self.spec,replace(a,run=reject),self.folder/'declined')
        self.assertEqual(r['pairs']['declared'],'HOLD')
        self.assertEqual(r['pairs']['panels'][0]['unavailable'],32)
        self.assertIsNone(r['pairs']['first'])
        r = audit(self.spec|dict(screen=1),a,self.folder/'incomplete')
        self.assertEqual(r['pairs']['declared'],'HOLD')
        self.assertEqual(r['pairs']['missing'],['reverse'])
        self.assertEqual(r['status'],'HOLD')

    def test_equal_but_changed_on_replay(self):
        calls = []
        def run(i,x):
            calls.append(x)
            if len(calls)>65:
                return {'other':True}
            return self.a.run(i,x)
        r = audit(self.spec,replace(self.a,run=run,oracle=lambda *args:True),self.folder/'changed')
        self.assertEqual(r['pairs']['reproduction']['reason'],'unstable')
        self.assertEqual(r['pairs']['reproduction']['minimality'],'unknown')
        self.assertEqual(r['status'],'HOLD')

    def test_shared_bias_and_legitimate_exception(self):
        for k in ('clean','shared','legitimate','two','missing'):
            row = study(1800,k,'inferred',64)
            self.assertEqual(bool(row['alerted']),k=='legitimate')
            self.assertEqual(bool(row['held']),k in ('two','missing'))
        self.assertEqual(study(1800,'one','declared',64)['reproduced'],1)

    def test_bad_settings_and_duplicate_coordinates(self):
        for invalid in (True,Equivalence(infer=False),Equivalence(('no',)),
                        Equivalence(('a','a')),Equivalence(['a']),Equivalence(reserve=7),
                        Equivalence(reserve=4),Equivalence(reserve=514),Equivalence(reserve=True)):
            with self.assertRaises(ValueError):
                describe(invalid,self.spec['rows'])
        spec,blocks = plan(self.spec,self.a)
        seen = (0,0,2,{},'ok',{},[])
        with self.assertRaises(ValueError):
            inspect(spec['pairs'],blocks,[seen,seen],42)
