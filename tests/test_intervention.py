from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.silent import repetition
from quality_engine.__main__ import main
from quality_engine.campaign import audit,plan
from quality_engine.campaign_report import export
from quality_engine.contracts import read
from quality_engine.local_demo import registered


class Interventions(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)/'integer'
        self.spec,self.adapter = registered('integer-study',budget=30)

    def test_known_and_unknown(self):
        for name,verdict in [('integer-study','CANDIDATE'),('integer-checked','FAIL')]:
            spec,a = registered(name)
            root = self.root/name
            r = audit(spec,a,root)
            self.assertEqual(r['counts'][verdict],1)
            self.assertEqual(r['minimum']['changes'],['units'])
            self.assertEqual(r['minimum']['case']['units'],18)
            self.assertEqual(r['minimum']['reason'],'reproduced')
            self.assertEqual(r['not_run'],0)
            self.assertEqual(r['status'],'HOLD')
            probe = r['intervention']
            self.assertEqual(probe['calls']+probe['reused'],18)
            self.assertEqual(probe['flagged_inputs'],1)
            file = export(root,r)/'report.html'
            self.assertIn('수치 규칙 재검사',file.read_text(encoding='utf8'))

    def test_pause_and_invalidation(self):
        called = []
        def run(i,row):
            called.append(row)
            return self.adapter.run(i,row)
        a = replace(self.adapter,run=run)
        r = audit(self.spec,a,self.root,stop_after=10)
        self.assertEqual(r['next_job']['phase'],'intervention')
        with self.assertRaises(ValueError):
            audit(self.spec,replace(a,numeric_axes=0),self.root,resume=True)
        self.assertEqual(len(called),10)
        r = audit(self.spec,a,self.root,resume=True)
        self.assertEqual(audit(self.spec,a,self.root,resume=True),r)
        self.assertEqual(len(called),r['costs']['calls'])
        self.assertEqual(r['costs']['calls'],25)

    def test_wrong_inputs_and_non_numeric(self):
        for limit in (True,-1,2):
            with self.assertRaises(ValueError):
                plan(self.spec,replace(self.adapter,numeric_axes=limit))
        with self.assertRaises(ValueError):
            plan(self.spec|dict(budget=25),self.adapter)
        r = audit(self.spec,replace(self.adapter,run=lambda i,row:{'text':'ok'}),self.root)
        self.assertEqual(r['intervention']['panels'][0]['outputs'],[])
        self.assertEqual(r['status'],'HOLD')
        self.assertIsNone(r['minimum'])

    def test_controlled_counterexamples(self):
        rows = repetition(0)
        step, = (x for x in rows if x['kind']=='step' and x['arm']=='probe')
        self.assertTrue(step['inferred'])
        self.assertFalse(step['found'])
        self.assertFalse(step['reproduced'])
        self.assertTrue(all(row['paid']<=47 for row in rows))

    def test_command(self):
        args = ['campaign','--out',str(self.root)]
        self.assertEqual(main(args+['--request','examples/integer.json','--stop-after','11']),3)
        self.assertEqual(main(args+['--resume']),1)
        report = read(self.root/'final/report.json')
        self.assertEqual(report['counts']['CANDIDATE'],1)

    def test_cross_check_early_inner_outer_and_step(self):
        for n,(fn,expected) in enumerate(((lambda x:x==11,'CANDIDATE'),(lambda x:x==2,'CANDIDATE'),
                                         (lambda x:x==19,'HOLD'),(lambda x:x>=18,'HOLD'))):
            a = replace(self.adapter,cross_check=True,
                        run=lambda i,row:dict(z=2*row['units']+int(fn(row['units']))))
            root = self.root/str(n)
            r = audit(self.spec,a,root)
            self.assertIn(expected,r['counts'])
            self.assertEqual(r['costs']['phases']['intervention'],17)
            self.assertEqual(r,audit(self.spec,a,root,resume=True))
            if expected=='CANDIDATE':
                self.assertTrue(r['minimum']['signals'][0].startswith('isolated:'))
                self.assertEqual(r['minimum']['reason'],'reproduced')
            else:
                self.assertIsNone(r['minimum'])
                self.assertGreater(r['intervention']['uncertain_inputs'],0)
            with self.assertRaises(ValueError):
                audit(self.spec,self.adapter,root,resume=True)

    def test_cross_check_with_missing_evidence(self):
        from quality_engine.explore import Rejected
        def run(i,x):
            if x['units']==14:
                raise Rejected()
            return dict(z=2*x['units']+int(x['units']==11))
        report = audit(self.spec,replace(self.adapter,run=run,cross_check=True),self.root)
        info = report['intervention']['panels'][0]['outputs'][0]['corroboration']
        self.assertEqual((info['status'],info['score']),('HOLD',None))
        self.assertEqual(report['counts']['REJECTED'],1)
        self.assertIsNone(report['minimum'])

    def test_same_numeric_behavior_can_have_opposite_labels(self):
        from examples.corroboration import experiment,labeled
        rows = experiment(200)
        step,interval = [r for r in rows if r['kind'] in ('step','interval')]
        self.assertEqual(step['score'],interval['score'])
        self.assertEqual([r['label'] for r in labeled([step,interval])],[False,True])
