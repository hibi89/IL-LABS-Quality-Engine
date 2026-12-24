from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.advisory import from_history,input_id
from quality_engine.campaign import audit
from quality_engine.campaign_report import export
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run


class Scores(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.req,self.a = registered('review-study',812,'hull15',88)

    def test_reference_and_inversion_do_not_change_planning(self):
        calls,scores,labels = [],[],[]
        def run(i,x):
            calls.append((i,x))
            return self.a.run(i,x)
        def judge(i,x,y):
            labels.append(1)
            return self.a.oracle(i,x,y)
        def measure(y):
            scores.append((len(calls),len(labels)))
            return 1-y.pop('risk')
        a = replace(self.a,run=run,oracle=judge)
        simple = audit(self.req,replace(a,review=None),self.root/'plain')
        plain = calls[:]
        calls.clear()
        labels.clear()
        good = audit(self.req,a,self.root/'good')
        self.assertEqual(good['review']['comparison']['tp'],32)
        self.assertEqual(good['review']['comparison']['tn'],32)
        self.assertEqual(calls,plain)
        calls.clear()
        labels.clear()
        a = replace(a,review=replace(a.review,measure=measure,version='inverted'))
        wrong = audit(self.req,a,self.root/'wrong')
        self.assertEqual(scores,[(65,0)]*64)
        self.assertEqual(calls,plain)
        self.assertEqual(wrong['review']['drift'],0)
        self.assertEqual(wrong['review']['comparison']['fpr'],1)
        self.assertEqual(wrong['review']['comparison']['fnr'],1)
        for k in ('status','cases','baseline','minimum','allocation','counts','decision'):
            self.assertEqual(simple[k],good[k])
            self.assertEqual(good[k],wrong[k])

    def test_missing_and_shifted_inputs_do_not_force_a_pass(self):
        def fail(y):
            if y['value']:
                raise ValueError('local diagnostic')
            return None
        for name,fn in [('absent',fail),('shifted',lambda y:.1)]:
            a = replace(self.a,review=replace(self.a.review,measure=fn,version=name))
            out = audit(self.req,a,self.root/name)
            report = out['review']
            self.assertEqual(report['counts']['held'],64)
            self.assertEqual(out['status'],'HOLD')
            self.assertIsNone(report['comparison']['fpr'])
            self.assertEqual(report['comparison']['overall_recall'],0)
            self.assertNotIn('local diagnostic',str(out))
            if name=='shifted':
                self.assertEqual(report['reasons'],{'distribution_shift':64})
            else:
                self.assertEqual(report['unavailable'],{'missing_score':32,'invalid_score':32})

    def test_no_truth_no_accuracy(self):
        r = audit(self.req,replace(self.a,oracle=None),self.root/'none')
        self.assertEqual(r['status'],'HOLD')
        self.assertIsNone(r['review']['comparison'])
        self.assertEqual(r['review']['unlabeled'],64)

    def test_overlaps_and_frozen_configuration(self):
        one = [dict(id=input_id(0,self.req['rows'][0]),score=.3,label=False)]
        two = [dict(id='control',score=.2,label=False)]
        with self.assertRaises(ValueError):
            from_history('score1',lambda y:.6,one,one)
        s = from_history('score1',lambda y:.6,one,two)
        r = audit(self.req,replace(self.a,review=s),self.root/'overlap')
        self.assertEqual(r['review'],dict(status='HOLD',reason='overlapping_samples'))
        dest = self.root/'current'
        paused = audit(self.req,self.a,dest,stop_after=65)
        self.assertEqual(paused['status'],'PAUSED')
        for study in (None,s,replace(self.a.review,version='different')):
            with self.assertRaises(ValueError):
                audit(self.req,replace(self.a,review=study),dest,resume=True)
        r = audit(self.req,self.a,dest,resume=True)
        folder = export(dest,r)
        self.assertIn('점수와 명세 대조',(folder/'report.html').read_text(encoding='utf8'))
        self.assertEqual(verify_run(dest)['calls'],69)
        self.assertEqual(r,audit(self.req,self.a,dest,resume=True))
