from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.admission import Admission, Constraint
from quality_engine.campaign import Adapter, audit
from quality_engine.explore import Rejected
from quality_engine.sampling import sample


class AdmissionTests(TestCase):
    def test_all_partial_three_bit_tables_against_explicit_models(self):
        hypotheses = [(bits,v) for bits in range(8) for v in range(8) if v&bits==v]
        for facts in product((None,'ok','rejected'),repeat=8):
            rule = Constraint(3)
            for m,fact in enumerate(facts):
                if fact:
                    rule.observe(m,fact)
            if 'ok' not in facts:
                self.assertEqual(rule.condition(),(0,0))
                continue
            choices = [(b,v) for b,v in hypotheses if all(
                not fact or ((m&b==v)==(fact=='ok')) for m,fact in enumerate(facts))]
            self.assertEqual(rule.refuted,not choices)
            if choices:
                mask = 7
                for bits,_ in choices:
                    mask &= bits
                self.assertEqual(rule.condition(),(mask,mask&choices[0][1]))
            else:
                self.assertEqual(rule.condition(),(0,0))

    def test_rejections_can_require_a_nonzero_axis_or_refute_the_class(self):
        rule = Constraint(3)
        rule.observe(0,'rejected')
        rule.observe(3,'ok')
        self.assertEqual(rule.condition(),(0,0))
        self.assertEqual(rule.condition(True),(7,3))
        rule.observe(4,'error:bad')
        rule.observe(2,'ok')
        self.assertEqual(rule.condition(),(2,2))
        rule.observe(6,'ok')
        self.assertEqual(rule.condition(),(2,2))
        rule.observe(4,'ok')
        self.assertTrue(rule.learned and rule.refuted)
        self.assertEqual(rule.condition(),(0,0))
        rule.observe(7,'rejected')
        self.assertEqual(rule.condition(True),(0,0))

    def exercise(self,mode,fn,n=6,d=6,budget=275,seed=81):
        calls = {}
        def observe(i,m):
            self.assertNotIn((i,m),calls)
            self.assertTrue(0<=i<n and 0<=m<1<<d)
            code = fn(i,m,len(calls))
            calls[i,m] = code
            return code,(code,) if code.startswith('error:') else (),()
        run = sample(observe,n,d,budget,seed,diversity=True,hull=True,sweep=8,
                     neighbors=d,census=mode)
        self.assertEqual(list(calls),[(j,m) for j,m,*_ in run['trace']])
        self.assertEqual(len(calls),budget)
        detail = run['decision']
        self.assertEqual(detail['rejected'],sum(c=='rejected' for c in calls.values()))
        if mode!='eligible':
            self.assertLessEqual(detail['promoted_rejections'],detail['promotions'])
            self.assertLessEqual(detail['promotions'],detail['preferred'])
            self.assertLessEqual(detail['preferred'],budget)
        return run

    def test_when_no_rejections_and_when_small_same_trace(self):
        for kind in (1,2,3):
            def ok(i,m,t):
                return 'error:X' if i<2 and m<kind else 'ok'
            def rejected(i,m,t):
                return 'rejected' if m&1 else ok(i,m,t)
            for f,b in ((ok,265),(rejected,64)):
                base = self.exercise('eligible',f,budget=b)
                for mode in Admission.designs:
                    result = self.exercise(mode,f,budget=b)
                    self.assertEqual(result['trace'],base['trace'])
                    self.assertEqual(result['decision']['promotions'],0)

    def test_complete_budgets_preserve_every_mask_under_changes(self):
        for d in (4,5,6,7):
            for seed in range(4):
                rng = Random(281+seed)
                errors = {j:set(rng.sample(range(1<<d),j%3)) for j in range(6)}
                def generate(j,m,t):
                    if m in errors[j]:
                        return 'error:X'
                    invalid = (m&1 if j%3==1 else (m&3).bit_count()==1 if j%3==2 else False)
                    return 'rejected' if invalid else 'ok'
                for mode in Admission.designs:
                    out = self.exercise(mode,generate,d=d,budget=6<<d,seed=seed)
                    self.assertEqual(out['per_block'],[1<<d]*6)
                    self.assertEqual(len(out['hits']),6)

    def test_nontrivial_order_and_explicit_rejections_are_paid(self):
        def generate(i,m,t):
            if i in (1,4) and m==40:
                return 'error:X'
            return 'rejected' if m&3 else 'ok'
        run = self.exercise('admission',generate)
        detail = run['decision']
        self.assertGreater(detail['promotions'],0)
        self.assertEqual(detail['refuted'],0)
        # A necessary axis can still be insufficient until more observations arrive.
        self.assertEqual(detail['promoted_rejections'],2)
        single = self.exercise('admission',lambda i,m,t:'rejected' if m&1 else 'ok')
        self.assertEqual(single['decision']['promoted_rejections'],0)
        self.assertGreater(detail['rejected'],0)
        failure = self.exercise('admission',lambda i,m,t:'unknown' if t==126 else generate(i,m,t))
        self.assertEqual(failure['decision']['census_stop'],'unavailable')

    def test_rejection_within_a_learned_interval_disables_preference(self):
        def variable(i,m,t):
            if t>145 and i>0:
                return 'ok' if m&1 else 'rejected'
            return 'rejected' if m&1 else 'ok'
        result = self.exercise('admission',variable,budget=360)
        self.assertGreater(result['decision']['withdrawn'],0)
        self.assertGreater(result['decision']['promoted_rejections'],0)

    def test_large_mixed_blocks_with_late_evidence(self):
        def run(i,m,t):
            if i==1 and m==250:
                return 'error:X'
            return 'rejected' if m&9 else 'ok'
        for key in ('rank-spread','admission'):
            res = self.exercise(key,run,d=9,n=3,budget=1536)
            self.assertEqual(res['per_block'],[512]*3)
            # The exception on mask 250 occurs before its normal rejection.
            self.assertEqual(res['decision']['rejected'],1152-1)
            self.assertEqual(len(res['hits']),1)

    def test_campaign_resume_forbids_policy_change(self):
        def run(i,x):
            if x['a'] or x['b']:
                raise Rejected()
            return dict(qty=int(x['c']))
        spec = dict(schema=1,run_id='domain',adapter='filter',revision='v1',policy='admission15',
                    seed=812,dimension=5,count=4,rows=[dict.fromkeys('abcde',False) for _ in range(4)],
                    clock=1,state='clean',budget=137,screen=128)
        adapter = Adapter('filter','v1','none',run)
        with TemporaryDirectory() as folder:
            root = Path(folder)/'study'
            self.assertEqual(audit(spec,adapter,root,stop_after=76)['status'],'PAUSED')
            with self.assertRaises(ValueError):
                audit(dict(spec,policy='eligible15'),adapter,root,resume=True)
            report = audit(spec,adapter,root,resume=True)
            self.assertEqual(report['counts'],dict(UNASSESSED=32,REJECTED=96))
            self.assertEqual(report['decision']['rejected'],96)
            self.assertGreater(report['decision']['promotions'],0)
            self.assertEqual(report,audit(spec,adapter,root,resume=True))

    def test_population_shapes_and_invalid_diagnostics(self):
        from examples.admission_study import population,validate
        for key,expected in (('fixed',[0,32,48]),('nonlinear',[0,16,32])):
            for i,r in enumerate(population(key,159)):
                self.assertEqual(sum(c[0]=='rejected' for c in r),expected[i%3])
        row = dict(method='admission',learned=6,refuted=3,withdrawn=1,preferred=25,
                   promotions=20,promoted_rejections=6,rejected=14,paid=460,budget=480)
        validate(row)
        for changes in (dict(learned=20),dict(preferred=10),dict(promoted_rejections=15),
                        dict(withdrawn=5),dict(budget=180),dict(method='eligible')):
            with self.assertRaises(ValueError):
                validate(dict(row,**changes))
