from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.advisory import describe,from_current,input_id,review
from quality_engine.campaign import audit,plan
from quality_engine.campaign_report import export
from quality_engine.contracts import read
from quality_engine.current import Scope,Sample,calibrate,apply
from quality_engine.drift import Panel
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run
from quality_engine.recurrence import prepare
from quality_engine.sovia import options


def cohort(t,flip=False,n=240):
    return Panel(t,[dict(id=f'v{t}.{i}',score=.8 if i%2 else .2,label=bool(i%2)!=flip)
                    for i in range(n)])


class CurrentTests(TestCase):
    def setUp(self):
        self.bank = prepare([(cohort(0,True),cohort(1,True)),(cohort(2),cohort(3))],bins=2)
        self.old = Scope.capture(release=b'a',inputs=b'bits',contract=b'zero',sensor=b'sensor')
        self.new = replace(self.old,release='1'*64)
        self.pilot = Sample(cohort(4),self.old)
        self.controls = Sample(cohort(5),self.old)
        self.items = [dict(id=f'x{i}',score=.8 if i%2 else .2) for i in range(100)]

    def fit(self,target=None):
        return calibrate(self.bank,self.pilot,self.controls,as_of=6,target=target or self.old)

    def test_bound_predictions_and_mismatch_hold(self):
        config = self.fit()
        self.assertEqual(config[-1].differences,[])
        result = apply(*config,self.items,at=6,target=self.old)
        self.assertEqual([x['decision'] for x in result['guarded']],[bool(i%2) for i in range(100)])
        for field in ('release','inputs','contract','sensor'):
            scope = replace(self.old,**{field:'a'*64})
            bound = self.fit(scope)
            self.assertEqual(bound[-1].differences,[field])
            report = apply(*bound,self.items,at=6,target=scope)
            for key in ('guarded','unrestricted'):
                self.assertEqual(len(report[key]),100)
                self.assertTrue(all(r==dict(reason='scope_changed',decision=None,probability=None)
                                    for r in report[key]))

    def test_identity_material_and_clocks(self):
        for wrong in ('','A'*64,'x'*64,'f'*63,False):
            with self.assertRaises(ValueError):
                replace(self.old,sensor=wrong)
        for missing in (None,b'','bytes',b''[:0]):
            with self.assertRaises(ValueError):
                Scope.capture(inputs=b'v',release=missing,contract=b'rule',sensor=b'm')
        for clock in (5,2,True):
            with self.assertRaises(ValueError):
                calibrate(self.bank,self.pilot,self.controls,as_of=clock,target=self.old)
        expired = calibrate(self.bank,self.pilot,self.controls,as_of=7,target=self.old)
        self.assertEqual(expired[-1].reason,'expired_labels')
        moved = calibrate(self.bank,self.pilot,replace(self.controls,scope=self.new),
                          as_of=6,target=self.new)
        self.assertEqual(moved[-1].reason,'scope_changed')
        for malformed in (None,self.controls.panel,replace(self.pilot,scope='name')):
            with self.assertRaises(ValueError):
                calibrate(self.bank,malformed,self.controls,as_of=6,target=self.new)

    def test_recalibration_retains_every_previous_id(self):
        before = self.fit(self.new)
        pilot = Sample(cohort(6,True),self.new)
        controls = Sample(cohort(7,True),self.new)
        newer = calibrate(self.bank,pilot,controls,as_of=8,target=self.new,previous=before)
        self.assertEqual(newer[-1].prior,before[-1].seal)
        self.assertEqual(newer[-1].selection.selected,0)
        self.assertGreaterEqual(len(newer[-1].earlier_ids),7*240)
        result = apply(*newer,self.items,at=8,target=self.new)
        self.assertEqual([r['decision'] for r in result['guarded']],[not i%2 for i in range(100)])
        for period in range(8):
            duplicate = [dict(id=f'v{period}.19',score=.9)]
            with self.assertRaises(ValueError):
                apply(*newer,duplicate,at=8,target=self.new)
        for item in (pilot,controls):
            row = item.panel.rows[0]
            key = row['id']
            for previous in ('v0.6','v4.2','v5.112'):
                row['id'] = previous
                with self.assertRaises(ValueError):
                    calibrate(self.bank,pilot,controls,as_of=8,target=self.new,previous=before)
            row['id'] = key


    def test_changed_scope_in_flight_and_receipt_integrity(self):
        model,gate,evidence = self.fit()
        with self.assertRaises(ValueError):
            apply(model,gate,evidence,self.items,at=6,target=self.new)
        with self.assertRaises(ValueError):
            apply(model,gate,evidence,self.items,at=5,target=self.old)
        for args in (dict(prior='bad'),dict(probe_scope=self.new),dict(target=self.new),
                     dict(earlier_ids=frozenset()),dict(binding='x'*64)):
            with self.assertRaises(ValueError):
                apply(model,gate,replace(evidence,**args),self.items,at=6,target=self.old)
        with self.assertRaises(ValueError):
            apply(model,replace(gate,negatives=9),evidence,self.items,at=6,target=self.old)
        with self.assertRaises(ValueError):
            apply(model,gate,evidence,[dict(id='new',score=.9,label=True)],at=6,target=self.old)
        model['score_counts'][1] += 1
        with self.assertRaises(ValueError):
            apply(model,gate,evidence,self.items,at=6,target=self.old)

    def test_incorrect_renewal_is_never_silently_reused(self):
        first = self.fit(self.new)
        pilot,control = [Sample(cohort(t,True),self.new) for t in (6,7)]
        for prior in (list(first),first[1:],first[:2]+(first[-1].selection,),
                      (dict(first[0],ids=[]),*first[1:])):
            with self.assertRaises(ValueError):
                calibrate(self.bank,pilot,control,as_of=8,target=self.new,previous=prior)
        with self.assertRaises(ValueError):
            calibrate(self.bank[1:],pilot,control,as_of=8,target=self.new,previous=first)
        old = replace(pilot,panel=replace(pilot.panel,at=5))
        with self.assertRaises(ValueError):
            calibrate(self.bank,old,control,as_of=8,target=self.new,previous=first)

    def test_no_support_no_credentials_for_predictions(self):
        self.pilot = Sample(cohort(4,n=28),self.old)
        self.assertEqual(self.fit()[-1].reason,'insufficient_probe')
        self.pilot = Sample(cohort(4),self.old)
        self.controls = Sample(cohort(5,n=16),self.old)
        bundle = self.fit()
        self.assertEqual(bundle[-1].reason,'unsupported_controls')
        result = apply(*bundle,self.items,at=6,target=self.old)
        self.assertTrue(all(v['decision'] is None for v in result['guarded']))

    def test_review_checks_revision_after_last_measurement_and_sample_ids(self):
        live = [self.old]
        def measure(value):
            live[0] = self.new
            return .3
        args = 'version',measure,self.bank,self.pilot,self.controls
        rows = [(0,0,0,{'a':True},'ok',{},None)]
        with self.assertRaises(ValueError):
            from_current(*args,as_of=6,scope=self.old)
        chosen = from_current(*args,as_of=6,scope=lambda:live[0])
        original = describe(chosen)
        with self.assertRaises(ValueError):
            review(chosen,original,rows)
        with self.assertRaises(ValueError):
            describe(chosen)
        with self.assertRaises(ValueError):
            describe(replace(chosen,scope=None))
        live[0] = self.old
        self.controls.panel.rows[0]['id'] = input_id(0,{'a':True})
        overlap = from_current(*args,as_of=6,scope=lambda:live[0])
        self.assertEqual(review(overlap,describe(overlap),rows)['reason'],'overlapping_samples')

    def test_pause_resume_changes_and_verified_reports(self):
        with TemporaryDirectory() as folder:
            for name,expected in (('review-revision',(None,0,1)),('review-renewed',(0,1,0)),
                                  ('review-unmarked',(1,0,0))):
                message = read(Path(__file__).resolve().parents[1]/'examples'/(name+'.json'))
                req,adapter = registered(name,**options(message))
                with self.assertRaises(ValueError):
                    plan(dict(req,clock=9),adapter)
                root = Path(folder)/name
                report = audit(req,adapter,root,stop_after=33)
                self.assertEqual(report['status'],'PAUSED')
                altered = replace(adapter.review,scope=lambda:self.old)
                with self.assertRaises(ValueError):
                    audit(req,replace(adapter,review=altered),root,resume=True)
                result = audit(req,adapter,root,resume=True)
                out = export(root,result)
                self.assertEqual(verify_run(root)['state'],'HOLD')
                html = (out/'report.html').read_text(encoding='utf8')
                self.assertIn('별도 대조 시점',html)
                self.assertEqual('변경으로 권고 보류' in html,name=='review-revision')
                self.assertEqual('독립 표본으로 재검산' in html,name=='review-renewed')
                m = result['review']['comparison']
                self.assertEqual((m['fpr'],m['overall_recall'],m['hold']),expected)

    def test_study_label_price_and_hidden_flip(self):
        from examples.scope_study import cohort as population, label_cost,scope,validate_row
        from quality_engine.contracts import digest
        for k in ('release','contract','late'):
            self.assertEqual([r['label'] for r in population(80,8,k).rows],
                             [not r['label'] for r in population(80,8,'stable').rows])
        self.assertEqual(scope('late'),scope('stable'))
        self.assertNotEqual(scope('release'),scope('stable'))
        self.assertEqual(label_cost('benign','renewed'),12480)
        row = dict(mode='release',method='bound',tp=0,tn=0,fp=0,fn=0,held_positive=900,
                   held_negative=300,total=1200,missing=39,fpr=None,overall_fpr=0,precision=None,
                   recall=None,fnr=None,overall_recall=0,hold=1,scored=0,clock=6,limit=4,
                   labels=11040,refresh_ns=0,revision=digest(vars(scope('release'))),
                   initial_revision=digest(vars(scope('stable'))),reason='scope_changed')
        validate_row(row)
        for changes in (dict(labels=9600),dict(reason=None),dict(refresh_ns=1),
                        dict(scored=1200),dict(initial_revision=row['revision']),dict(clock=8)):
            with self.assertRaises(ValueError):
                validate_row(dict(row,**changes))
