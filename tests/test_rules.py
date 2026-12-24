from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.rules import fixture
from quality_engine.campaign import Violations,audit,plan
from quality_engine.campaign_report import export
from quality_engine.local_demo import fixture as quota,request
from quality_engine.receipt import verify_run


class Rules(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'fresh'
        self.spec,self.a,self.calls = fixture(14000,'both')

    def test_named_issues_survive_combined_failures(self):
        pauses = []
        def oracle(i,row,output):
            if len(self.calls)<17:
                pauses.append(len(self.calls))
            return self.a.oracle(i,row,output)
        a = replace(self.a,oracle=oracle)
        r = audit(self.spec,a,self.root,stop_after=27)
        self.assertEqual(r['next_job']['phase'],'reproduction')
        self.assertEqual(len(self.calls),27)
        with self.assertRaises(ValueError):
            audit(self.spec,replace(a,reproduce_limit=1),self.root,resume=True)
        r = audit(self.spec,a,self.root,resume=True)
        self.assertEqual(r['minimum']['changes'],['a','b'])
        self.assertEqual(r['additional_minima'][0]['changes'],['c'])
        self.assertNotEqual(r['minimum']['scope'],r['additional_minima'][0]['scope'])
        self.assertEqual(r['rule_coverage'],dict(detected=['AB','C'],attempted=['AB','C'],not_run=[]))
        self.assertEqual(r['counts'],dict(PASS=6,FAIL=10))
        self.assertFalse(pauses)
        exported = export(self.root,r)
        self.assertIn('규칙별 재현',(exported/'report.html').read_text(encoding='utf8'))
        self.assertEqual(audit(self.spec,a,self.root,resume=True),r)
        self.assertEqual(verify_run(self.root)['calls'],len(self.calls))
        self.assertEqual(len(self.calls),30)

    def test_reproduction_limits_and_omissions(self):
        r = audit(self.spec|dict(budget=20),self.a,self.root)
        self.assertEqual(r['costs']['calls'],20)
        self.assertEqual(r['minimum']['minimality'],'unknown')
        self.assertEqual(r['rule_coverage']['not_run'],['C'])
        r = audit(self.spec,replace(self.a,reproduce_limit=1),self.root/'other')
        self.assertEqual(r['rule_coverage']['not_run'],['C'])
        self.assertEqual(r['minimum']['changes'],['a','b'])

    def test_invalid_ids_and_rules(self):
        self.assertEqual(Violations('z','a').ids,('a','z'))
        for args in [(),('a','a'),('x y',),('=value',),(None,),list(map(str,range(17)))]:
            with self.assertRaises(ValueError):
                Violations(*args)
        for cap in (0,-1,True,'2',17):
            with self.assertRaises(ValueError):
                plan(self.spec,replace(self.a,reproduce_limit=cap))
        a = replace(self.a,oracle=lambda i,x,y:Violations('a','a'))
        self.assertEqual(audit(self.spec,a,self.root)['counts'],{'HOLD':16})

    def test_untyped_failure_does_not_substitute_a_rule(self):
        def oracle(i,x,y):
            if y['first']:
                return Violations('AB')
            return False if y['second'] else True
        r = audit(self.spec,replace(self.a,oracle=oracle),self.root)
        self.assertEqual(r['minimum']['changes'],['a','b'])
        self.assertEqual(r['minimum']['minimality'],'unknown')
        self.assertIsNone(r['additional_minima'][0]['rule_id'])
        self.assertEqual(r['additional_minima'][0]['changes'],['c'])

    def test_candidate_must_identify_the_same_rule(self):
        a = quota()
        def oracle(i,x,y):
            return True if a.oracle(i,x,y) else Violations('capacity')
        for k,rule in enumerate((None,'unrelated','capacity')):
            adapter = replace(a,oracle=oracle,candidate=replace(a.candidate,rule_id=rule))
            r = audit(request(),adapter,self.root/str(k))
            self.assertEqual(r['minimum']['rule_id'],'capacity')
            if rule=='capacity':
                self.assertTrue(r['repair']['link']['verified'])
                self.assertEqual(r['repair']['link']['rule_id'],rule)
            else:
                self.assertIsNone(r['repair'])
                self.assertEqual(r['reason'],'unlinked_candidate')
                self.assertNotIn('verification',r['costs']['phases'])
