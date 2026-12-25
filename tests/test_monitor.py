from dataclasses import replace
from fractions import Fraction
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine import current,monitor
from quality_engine.advisory import check_current,describe,from_current,input_id,renew_current,review
from quality_engine.campaign import audit
from quality_engine.campaign_report import export
from quality_engine.contracts import read
from quality_engine.drift import Panel
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run
from quality_engine.recurrence import prepare
from quality_engine.sovia import options


def cohort(t,flip=False,n=240,prefix='w'):
    return Panel(t,[dict(id=f'{prefix}{t}.{i}',score=.8 if i%2 else .2,label=bool(i%2)!=flip)
                    for i in range(n)])


class NegativeCheck(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = prepare([(cohort(0,True),cohort(1,True)),(cohort(2),cohort(3))],bins=2)
        cls.identity = current.Scope.capture(release=b'r',sensor=b's',inputs=b'x',contract=b'c')

    def setUp(self):
        def data(t,flip=False,n=240,prefix='w'):
            return current.Sample(cohort(t,flip,n,prefix),self.identity)
        self.data = data
        self.scope = self.identity
        self.study = from_current('negative',lambda y:y['score'],self.bank,data(4),data(5),
                                  as_of=6,scope=lambda:self.scope)
        self.watch = data(6,True,120,'probe')
        self.items = [dict(id='check'+str(i),score=.8 if i%2 else .2) for i in range(60)]

    def test_exact_binomial_inclusive_tail(self):
        self.assertIsNone(monitor.upper_tail(0,0))
        self.assertEqual(monitor.upper_tail(1,1),Fraction(1,20))
        for n in range(1,9):
            trials = list(product((0,1),repeat=n))
            for k in range(n+1):
                num = sum(19**x.count(0) for x in trials if sum(x)>=k)
                self.assertEqual(monitor.upper_tail(n,k),Fraction(num,20**n))
        for bad in ((2,3),(True,1),(2,False),(-1,0),(241,240)):
            with self.assertRaises(ValueError):
                monitor.upper_tail(*bad)

    def test_same_release_and_commanded_refresh(self):
        study = check_current(self.study,self.watch,size=120)
        history = study.history
        self.assertTrue(history.alarm)
        self.assertEqual((history.flags,history.decided,history.negatives),(60,60,60))
        held = monitor.apply(study.learner,study.gate,history,self.items,at=6,target=self.identity)
        self.assertEqual({v['reason'] for v in held['guarded']},{'negative_alarm'})
        self.assertTrue(all(v['decision'] is None for v in held['unrestricted']))
        new = renew_current(study,self.bank,self.data(6,True),self.data(7,True),as_of=8)
        self.assertTrue(new.history.renewed)
        self.assertEqual(new.history.active.prior,history.original)
        out = monitor.apply(new.learner,new.gate,new.history,self.items,at=8,target=self.identity)
        self.assertEqual([v['decision'] for v in out['guarded']],[not i%2 for i in range(60)])
        with self.assertRaises(ValueError):
            renew_current(new,self.bank,self.data(8),self.data(9),as_of=10)
        with self.assertRaises(ValueError):
            monitor.apply(new.learner,new.gate,new.history,self.items,at=7,target=self.identity)

    def test_no_optional_refresh_and_no_repeated_inspection(self):
        clean = check_current(self.study,self.data(6,False,120,'other'),size=120)
        self.assertFalse(clean.history.alarm)
        self.assertIsNone(clean.history.reason)
        with self.assertRaises(ValueError):
            renew_current(clean,self.bank,self.data(6),self.data(7),as_of=8)
        with self.assertRaises(ValueError):
            check_current(clean,self.watch,size=120)
        for sample,size in ((self.watch,60),(self.watch,120.0),(self.data(5),240),
                            (self.data(7),240),(self.data(6,n=90),90)):
            with self.assertRaises(ValueError):
                check_current(self.study,sample,size=size)

    def test_missing_and_empty_negative_denominators(self):
        for field,value in (('score',None),('label',True)):
            probe = self.data(6,False,120)
            for r in probe.panel.rows:
                r[field] = value
            incomplete = check_current(self.study,probe,size=120)
            self.assertEqual(incomplete.history.reason,'no_decided_negatives')
            self.assertIsNone(incomplete.history.alarm)
            with self.assertRaises(ValueError):
                renew_current(incomplete,self.bank,self.data(6),self.data(7),as_of=8)

    def test_overlap_with_any_role_is_invalid(self):
        for t in range(6):
            sample = self.data(6,True,120,'probe')
            sample.panel.rows[0]['id'] = 'w'+str(t)+'.0'
            with self.assertRaises(ValueError):
                check_current(self.study,sample,size=120)
        self.watch.panel.rows[0]['id'] = input_id(5,{'b':True})
        study = check_current(self.study,self.watch,size=120)
        for t in (6,7):
            x,y = self.data(6,True),self.data(7,True)
            (x if t==6 else y).panel.rows[0]['id'] = self.watch.panel.rows[0]['id']
            with self.assertRaises(ValueError):
                renew_current(study,self.bank,x,y,as_of=8)
        new = renew_current(study,self.bank,self.data(6,True),self.data(7,True),as_of=8)
        for option in (study,new):
            record = (5,0,1,dict(b=True),'ok',dict(score=.2),())
            self.assertEqual(review(option,describe(option),[record])['reason'],'overlapping_samples')
            with self.assertRaises(ValueError):
                monitor.apply(option.learner,option.gate,option.history,
                              [dict(id=self.watch.panel.rows[0]['id'],score=.2)],at=option.history.as_of,
                              target=self.identity)

    def test_evidence_and_live_identity_bound(self):
        study = check_current(self.study,self.watch,size=120)
        original = describe(study)
        self.watch.panel.rows[0]['label'] = False
        self.assertEqual(describe(study),original)
        for patch in (dict(flags=0),dict(source='bad'),dict(size=60),dict(renewed=True)):
            with self.assertRaises(ValueError):
                describe(replace(study,history=replace(study.history,**patch)))
        self.scope = replace(self.identity,release='1'*64)
        with self.assertRaises(ValueError):
            describe(study)
        with self.assertRaises(ValueError):
            check_current(self.study,self.watch,size=120)

    def test_reports_and_resume(self):
        with TemporaryDirectory() as folder:
            for name,expected in (('review-monitor',(None,0,1)),('review-resampled',(0,1,0))):
                msg = read(Path('examples')/(name+'.json'))
                request,adapter = registered(name,**options(msg))
                root = Path(folder)/name
                self.assertEqual(audit(request,adapter,root,stop_after=19)['status'],'PAUSED')
                changed = replace(adapter.review,history=replace(adapter.review.history,flags=0))
                with self.assertRaises(ValueError):
                    audit(request,replace(adapter,review=changed),root,resume=True)
                result = audit(request,adapter,root,resume=True)
                out = export(root,result)
                self.assertEqual(verify_run(root)['state'],'HOLD')
                m = result['review']['comparison']
                self.assertEqual((m['fpr'],m['overall_recall'],m['hold']),expected)
                html = (out/'report.html').read_text(encoding='utf8')
                self.assertIn('오경고 증가 감지',html)
                self.assertEqual('재검산 전 권고 보류' in html,name=='review-monitor')
                self.assertEqual('독립 표본으로 재검산' in html,name=='review-resampled')

    def test_future_never_used_and_timing_restrictions(self):
        from examples.monitor_study import cohort as sample,validate
        for t in range(4,8):
            self.assertEqual(sample(8,t,'stable'),sample(8,t,'late'))
        a,b = sample(8,8,'stable'),sample(8,8,'late')
        for r,s in zip(a.rows,b.rows):
            self.assertEqual(dict(r,label=not r['label']),s)
        labels = sample(8,6,'stable',alarm=True)
        self.assertTrue(set(r['id'] for r in labels.rows).isdisjoint(
            r['id'] for r in sample(8,6,'stable').rows))
        d = dict(mode='stable',method='sample120',size=120,clock=8,labels=12600,
                 extra_labels=1560,renewed=1,signal=1,unavailable=0,decided=60,
                 negatives=60,flags=60,probe='x',tp=1200,fp=0,tn=0,fn=0,held_positive=0,
                 held_negative=0,missing=0,total=1200,fpr=None,overall_fpr=None,precision=1,
                 recall=1,fnr=0,overall_recall=1,hold=0,reason=None,inspect_ns=1,
                 refresh_ns=1,apply_ns=1)
        validate(d)
        for patch in (dict(extra_labels=120),dict(flags=0),dict(renewed=0),dict(clock=6),
                      dict(unavailable=1),dict(decided=121)):
            with self.assertRaises(ValueError):
                validate(dict(d,**patch))
