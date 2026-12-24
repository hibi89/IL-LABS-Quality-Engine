from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.explore import Rejected
from quality_engine.sampling import sample


class EligibilityTests(TestCase):
    def exercise(self,fn,n=6,d=6,budget=275,mode='eligible',seed=1812):
        seen = {}
        def observe(j,m):
            self.assertNotIn((j,m),seen)
            self.assertIn(j,range(n))
            self.assertIn(m,range(1<<d))
            answer = fn(j,m,len(seen))
            seen[j,m] = answer
            return answer, (answer,) if answer.startswith('error:') else (),()
        run = sample(observe,n,d,budget,seed,diversity=True,hull=True,sweep=8,
                     neighbors=d,census=mode)
        self.assertEqual([(j,m,s) for j,m,_,s,_ in run['trace']],
                         [(j,m,s) for (j,m),s in seen.items()])
        self.assertEqual(sum(run['per_block']),len(seen))
        self.assertEqual(len(seen),budget)
        info = run['decision']
        if mode in ('eligible','isolate'):
            self.assertEqual(info['rejected'],sum(x=='rejected' for x in seen.values()))
            for tag,block in (('empty','clean_block'),('single','single_block')):
                t = info[tag+'_at']
                if t is None:
                    self.assertIsNone(info[tag+'_rejected'])
                else:
                    history = [s for j,_,_,s,_ in run['trace'][:t] if j==info[block]]
                    self.assertEqual(len(history),1<<d)
                    self.assertEqual(history.count('rejected'),info[tag+'_rejected'])
                    self.assertLess(history.count('rejected'),1<<d)
                    self.assertEqual(sum(s.startswith('error:') for s in history),int(tag=='single'))
                    if mode=='isolate':
                        self.assertNotIn('rejected',history)
        return run

    def test_complete_rejection_is_not_a_clean_block(self):
        r = self.exercise(lambda *_:'rejected',budget=384)
        self.assertEqual(r['decision']['fully_rejected'],6)
        self.assertIsNone(r['decision']['empty_at'])
        self.assertEqual(r['hits'],[])

    def test_rejection_does_not_hide_the_next_block(self):
        r = self.exercise(lambda j,m,i:'rejected' if j==0 else 'ok')
        self.assertEqual(r['decision']['clean_block'],1)
        self.assertEqual(r['decision']['fully_rejected'],1)
        self.assertFalse(r['hits'])

    def test_one_exception_with_no_accepted_observation(self):
        fn = lambda j,m,t:'error:X' if not m else 'rejected'
        d = self.exercise(fn,budget=384)['decision']
        self.assertIsNone(d['empty_at'])
        self.assertIsNone(d['single_at'])

    def test_mixed_block_support(self):
        f = lambda j,m,i:'rejected' if m&1 else 'ok'
        primary = self.exercise(f)['decision']
        self.assertEqual(primary['empty_rejected'],32)
        self.assertIsNone(primary['census_stop'])
        self.assertIsNone(self.exercise(f,mode='isolate')['decision']['empty_at'])
        self.assertEqual(self.exercise(f,mode='confirm')['decision']['census_stop'],'unavailable')

    def test_unknown_and_unstable_are_not_rejections(self):
        for signal in ('unstable','timeout','unobserved'):
            for key in ('eligible','isolate'):
                r = self.exercise(lambda j,m,t: signal if t==2 else 'ok',mode=key)
                d = r['decision']
                self.assertEqual(d['census_stop'],'unavailable')
                self.assertEqual(d['rejected'],0)
                self.assertIsNone(d['empty_at'])

    def test_full_space_with_mixed_domains(self):
        rng = Random(80)
        for key in ('eligible','isolate'):
            for d in range(4,9):
                for rep in range(6):
                    active = [set(rng.sample(range(1<<d),1 if i<4 else 0)) for i in range(6)]
                    def generate(j,m,t):
                        if m in active[j]:
                            return 'error:X'
                        return 'rejected' if j<5 and m&1 else 'ok'
                    all_rows = self.exercise(generate,d=d,budget=6<<d,mode=key,seed=rep)
                    self.assertEqual(len(all_rows['hits']),4)
                    self.assertEqual(all_rows['per_block'],[1<<d]*6)

    def test_no_rejection_uses_existing_trace(self):
        for threshold in (1,2,3):
            f = lambda j,m,t: 'error:x' if j<2 and m<threshold else 'ok'
            old = self.exercise(f,mode='confirm')
            for mode in ('isolate','eligible'):
                self.assertEqual(self.exercise(f,mode=mode)['trace'],old['trace'])

    def test_campaign_retains_individual_rejections_on_resume(self):
        from quality_engine.campaign import Adapter,audit
        def run(i,x):
            if x['a']:
                raise Rejected()
            return dict(qty=int(x['b']))
        spec = dict(schema=1,run_id='domain',adapter='filter',revision='v1',policy='eligible15',
                    seed=812,dimension=4,count=3,rows=[dict.fromkeys('abcd',False) for _ in range(3)],
                    clock=1,state='clean',budget=56,screen=48)
        adapter = Adapter('filter','v1','none',run)
        with TemporaryDirectory() as folder:
            root = Path(folder)/'study'
            self.assertEqual(audit(spec,adapter,root,stop_after=18)['status'],'PAUSED')
            report = audit(spec,adapter,root,resume=True)
            self.assertEqual(report['counts'],dict(UNASSESSED=24,REJECTED=24))
            self.assertEqual(report['decision']['rejected'],24)
            self.assertEqual(report['decision']['empty_rejected'],8)
            self.assertEqual(report,audit(spec,adapter,root,resume=True))

    def test_impossible_pair_stays_in_full_denominator(self):
        from examples.domain_study import targets
        groups = [[('rejected' if m&1 else 'ok',(),()) for m in range(64)] for _ in range(20)]
        n,points,_ = targets(405,'opposite','accepted',groups)
        self.assertEqual((n,len(points)),(8,0))
        n,points,_ = targets(405,'opposite','before',groups)
        self.assertEqual((n,len(points)),(8,8))
        self.assertFalse(any(m==0 for _,m in points))
        for j,m in points:
            self.assertIn((j,m^63),points)

    def test_evaluator_does_not_relabel_a_rejection(self):
        from examples.domain_study import evaluate,validate
        groups = [[('rejected' if m&1 else 'ok',(),()) for m in range(64)] for _ in range(20)]
        designs = [dict(changes=dict.fromkeys(range(6),True)) for _ in groups]
        data = evaluate(472,designs,groups,[],budgets=(480,),methods=('eligible','confirm'))
        for r in data:
            validate(r)
            with self.assertRaises(ValueError):
                validate(dict(r,rejected=r['rejected']+1))
            if r['scope']=='accepted' and r['mode']=='opposite':
                self.assertEqual((r['feasible'],r['found'],r['total']),(0,0,8))
                self.assertIsNone(r['at95'])
            if r['method']=='confirm':
                self.assertEqual(r['census_stop'],'unavailable')
            else:
                self.assertIsNotNone(r['empty_at'])
