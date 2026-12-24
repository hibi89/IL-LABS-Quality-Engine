from dataclasses import replace
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.advisory import from_history
from quality_engine.calibration import fit
from quality_engine.campaign import audit
from quality_engine.campaign_report import export
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run
from quality_engine.risk import _rank, decided_gate, triage


def examples(name, n, s, y=False):
    return [dict(id=name+str(i),score=s,label=y) for i in range(n)]


class Decisions(TestCase):
    def setUp(self):
        self.train = examples('a',120,.1)+examples('b',120,.9,True)
        self.model = fit(self.train,bins=2,minimum=10)

    def test_integer_reference_for_both_targets(self):
        for d in (20,25):
            for n in (*range(130),192,243,480,660,2400):
                k = _rank(n,d)
                weight = sum(comb(n,i)*(d-1)**(n-i) for i in range(k))
                self.assertLessEqual(20*weight,d**n)
                self.assertGreater(20*(weight+comb(n,k)*(d-1)**(n-k)),d**n)
        self.assertEqual([_rank(i,25) for i in (73,74)],[0,1])

    def test_held_normals_do_not_fund_positive_alerts(self):
        controls = examples('x',58,.1)+examples('y',60,.95)+examples('m',500,None)
        gate = decided_gate(self.model,controls)
        self.assertEqual((gate.cutoff,gate.checks,gate.decided_controls),(None,1,58))
        self.assertEqual(gate.negatives,118)
        self.assertEqual(gate.control_flags,0)
        controls.extend(examples('add',1,.1))
        gate = decided_gate(self.model,controls)
        self.assertEqual(gate.cutoff,.95)
        self.assertEqual(gate.checks,12)
        self.assertEqual((gate.decided_controls,gate.control_flags),(59,0))
        items = [dict(id='z'+str(i),score=(.1,.1,.95,.96)[i%4]) for i in range(20)]
        result = triage(self.model,gate,items)
        self.assertEqual([x['decision'] for x in result['guarded']],
                         [False,False,None,True]*5)
        self.assertEqual(result['decided_percent'],5)
        self.assertIsNone(decided_gate(self.model,controls,percent=4).cutoff)

    def test_select_last_supported_grid_point_and_no_overlapping_ids(self):
        controls = examples('n',120,.1)+examples('h',1,.99)+examples('u',8,.855)
        gate = decided_gate(self.model,controls,percent=5)
        self.assertEqual((gate.decided_controls,gate.control_flags,gate.cutoff),(121,1,.855))
        self.assertEqual(gate.checks,31)
        with self.assertRaises(ValueError):
            decided_gate(self.model,self.train)
        with self.assertRaises(ValueError):
            triage(self.model,gate,[dict(id='u1',score=1.)])
        for x in (True,0,4.0,-1,None,6):
            with self.assertRaises(ValueError):
                decided_gate(self.model,controls,percent=x)

    def test_no_data_and_shift_hold(self):
        gate = decided_gate(self.model,examples('wrong',200,.9,True))
        self.assertIsNone(gate.cutoff)
        self.assertEqual(gate.decided_controls,0)
        y = triage(self.model,gate,[dict(id='shift'+str(i),score=.9) for i in range(80)])
        self.assertEqual({x['reason'] for x in y['guarded']},{'distribution_shift'})
        z = triage(self.model,gate,[dict(id='null'+str(i),score=None) for i in range(80)])
        self.assertEqual({x['reason'] for x in z['guarded']},{'inference_unavailable'})

    def test_plan_binds_target_but_keeps_acquisition_and_independent_verdict(self):
        req,a = registered('review-study',812,'hull15',88)
        controls = examples('w',90,.1)+examples('e',20,.85)
        def review(percent):
            return from_history('test-v1',lambda y:y['risk'],self.train,controls,
                                bins=2,minimum=10,decided_percent=percent)
        gate = replace(a,review=review(5))
        with TemporaryDirectory() as folder:
            root = Path(folder)/'review'
            plain = audit(req,replace(a,review=None),Path(folder)/'plain')
            pause = audit(req,gate,root,stop_after=32)
            self.assertEqual(pause['status'],'PAUSED')
            with self.assertRaises(ValueError):
                audit(req,replace(a,review=review(4)),root,resume=True)
            result = audit(req,gate,root,resume=True)
            self.assertEqual(result['cases'],plain['cases'])
            self.assertEqual(result['counts'],{'PASS':32,'FAIL':32})
            info = result['review']
            self.assertEqual(info['status'],'ADVISORY')
            self.assertEqual(info['counts']['held'],32)
            self.assertEqual(info['comparison']['overall_fpr'],0)
            self.assertEqual(info['comparison']['overall_recall'],0)
            html = (export(root,result)/'report.html').read_text(encoding='utf8')
            self.assertIn('설정 목표 5%',html)
            self.assertIn('보류 포함 정상 오경고율',html)
            self.assertEqual(verify_run(root)['state'],'HOLD')
