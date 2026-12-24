from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.campaign import audit
from quality_engine.local_demo import fixture,request
from quality_engine.repair import validate_suite
from quality_engine.receipt import verify_run
from quality_engine.campaign_report import export


class Linkage(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'run'
        self.a = fixture()
        self.c = self.a.candidate

    def test_correct_source_and_oracle(self):
        r = audit(request(),self.a,self.root)
        self.assertTrue(r['repair']['link']['verified'])
        self.assertEqual([c['verdict'] for c in r['repair']['link']['checks']],
                         ['FAIL','PASS']*2)
        self.assertEqual(r['costs']['calls'],55)
        self.assertEqual(r['status'],'HOLD')

    def test_wrong_observation_cannot_prove_change(self):
        runs = []
        def wrong(path,x):
            runs.append(1)
            if x==self.c.cases[0]['input'] and path.read_bytes()!=self.c.change:
                return {'different':False}
            return self.c.runner(path,x)
        adapter = replace(self.a,candidate=replace(self.c,runner=wrong))
        r = audit(request(),adapter,self.root,stop_after=44)
        self.assertEqual(r['next_job']['phase'],'verification')
        r = audit(request(),adapter,self.root,resume=True)
        export(self.root,r)
        self.assertEqual(r['reason'],'inconsistent_candidate')
        self.assertEqual(r['repair']['status'],'HOLD')
        self.assertTrue(r['repair']['reproduced'])
        self.assertFalse(r['repair']['link']['verified'])
        self.assertFalse(r['repair']['link']['checks'][0]['matches_observation'])
        self.assertEqual(r,audit(request(),adapter,self.root,resume=True))
        self.assertEqual(verify_run(self.root)['calls'],55)
        self.assertEqual(len(runs),12)

    def test_wrong_fix_even_if_separately_accepted(self):
        expected = {'allowed':True,'other':False}
        cases = [self.c.cases[0]|dict(expect=expected)]+self.c.cases[1:]
        def bad(path,x):
            if x==cases[0]['input'] and path.read_bytes()==self.c.change:
                return expected
            return self.c.runner(path,x)
        c = replace(self.c,cases=cases,suite_id=validate_suite(cases),runner=bad)
        r = audit(request(),replace(self.a,candidate=c),self.root)
        self.assertEqual(r['repair']['status'],'HOLD')
        self.assertEqual(r['repair']['link']['checks'][1]['verdict'],'FAIL')
        self.assertTrue(all(x['status']=='PASS' for x in r['repair']['observations'][1]))

    def test_changed_output_during_reproduction(self):
        calls = []
        def drift(i,x):
            calls.append(1)
            y = self.a.run(i,x)
            return (y|dict(extra=True)) if len(calls)>34 and not self.a.oracle(i,x,y) else y
        r = audit(request(),replace(self.a,run=drift),self.root)
        self.assertEqual(r['reason'],'unreproduced')
        self.assertIsNone(r['repair'])
        self.assertNotIn('verification',r['costs']['phases'])
