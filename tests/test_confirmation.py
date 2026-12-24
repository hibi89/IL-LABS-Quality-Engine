from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.confirmation import greedy, MODES
from quality_engine.sampling import sample, proposals


class ConfirmationTests(TestCase):
    def screen(self,mode='confirm',budget=230,second=True,d=6,n=5,seed=812,fn=None):
        seen = {}
        first = [proposals(d,'projection',seed+j,min(32,1<<d))[0] for j in range(n)]
        def observe(j,m):
            self.assertNotIn((j,m),seen)
            self.assertIn(m,range(1<<d))
            if fn is not None:
                s = fn(j,m,len(seen))
            else:
                fault = j<2 and (m==first[j] or (second and m==(first[j]^12)))
                s = 'error:X' if fault else 'ok'
            seen[j,m] = s
            return s,(s,) if s.startswith('error:') else (),()
        result = sample(observe,n,d,budget,seed,hull=True,diversity=True,
                        neighbors=d,sweep=8,census=mode)
        self.assertEqual(len(seen),budget)
        self.assertEqual(list(seen),[tuple(x[:2]) for x in result['trace']])
        self.assertEqual(sum(result['per_block']),budget)
        detail = result['decision']
        total = sum(v for k,v in detail.items() if k.startswith('paid_'))
        self.assertLessEqual(total+detail['probes'],budget)
        if detail.get('paid_confirm'):
            self.assertIsNotNone(detail['chosen'])
            self.assertTrue(detail['empty_at'])
        if detail.get('single_at'):
            i = detail['single_at']
            s = [v for j,m,_,v,_ in result['trace'][:i] if j==detail['single_block']]
            self.assertEqual(len(s),1<<d)
            self.assertEqual(sum(x.startswith('error:') for x in s),1)
        return result

    def test_geometric_order_matches_exhaustive_choice(self):
        rng = Random(719)
        for d in range(2,9):
            for _ in range(3):
                size = 1<<d
                order = rng.sample(range(size),size)
                prefix = rng.sample(order,rng.randrange(size))
                observed = set(prefix)
                def cost(y):
                    return d*int((y^(size-1)) in observed)+sum(
                        (y^(1<<i)) in observed for i in range(d))
                for m in greedy(d,order,prefix):
                    expected = min((v for v in order if v not in observed),key=cost)
                    self.assertEqual(m,expected)
                    observed.add(m)
                self.assertEqual(len(observed),size)

    def test_two_blocks_confirm_only_one_if_unique(self):
        run = self.screen(second=False)
        d = run['decision']
        self.assertEqual(d['chosen'],d['single_block'])
        self.assertGreater(d['paid_confirm'],0)
        self.assertIsNone(d['repeat_at'])
        self.assertEqual(d['paid_finish'],0)
        self.assertLess(run['per_block'][1],64)

    def test_known_pair_opens_other_block(self):
        run = self.screen()
        d = run['decision']
        self.assertLess(d['empty_at'],d['repeat_at'])
        self.assertGreater(d['paid_confirm'],0)
        self.assertGreater(d['paid_finish'],0)
        self.assertEqual(len(run['hits']),4)
        self.assertEqual(run['per_block'][3],run['per_block'][4])
        self.assertEqual(self.screen('no-confirm')['decision']['paid_confirm'],0)
        self.assertEqual(self.screen('no-completion')['decision']['paid_finish'],0)
        self.assertEqual(self.screen('no-spread')['per_block'][3],64)

    def test_spread_after_empty_before_repeat(self):
        f = lambda *_: 'ok'
        rows = self.screen(fn=f)
        d = rows['decision']
        self.assertIsNone(d['repeat_at'])
        self.assertTrue(d['empty_at'])
        self.assertGreater(d['paid_spread'],0)
        self.assertLessEqual(max(rows['per_block'][1:])-min(rows['per_block'][1:]),1)
        self.assertNotEqual(rows['trace'],self.screen('no-geometry',fn=f)['trace'])

    def test_unavailable_and_broad_stop(self):
        for reason,s in (('unavailable','unstable'),('broad','error:X')):
            row = self.screen(fn=lambda j,m,t: s if t>=120 else 'ok')
            self.assertEqual(row['decision']['census_stop'],reason)
            self.assertFalse(row['decision']['census_pending'])

    def test_same_small_input_and_interrupt(self):
        baseline = self.screen('census',budget=59)
        for key in MODES:
            self.assertEqual(baseline['trace'],self.screen(key,budget=59)['trace'])
            path = self.screen(key,budget=150)['trace']
            self.assertEqual(path,self.screen(key,budget=151)['trace'][:150])

    def test_one_hit_on_last_mask_of_block(self):
        a = self.screen(fn=lambda *_:'ok')
        t = a['decision']['empty_at']
        b = self.screen(fn=lambda j,m,i:'error:X' if i+1==t else 'ok')
        self.assertEqual(b['decision']['single_at'],t)

    def test_whole_space_including_lazy_order(self):
        rng = Random(711)
        for d in range(2,10):
            n=4
            for key in MODES:
                loc = [set(rng.sample(range(1<<d),j if j<3 else 0)) for j in range(n)]
                fn = lambda j,m,t: 'error:one' if m in loc[j] else 'ok'
                run = self.screen(key,n*(1<<d),d=d,n=n,fn=fn)
                self.assertEqual(len(run['hits']),3)
                self.assertEqual(run['per_block'],[1<<d]*n)
        high = self.screen(d=12,n=2,budget=4200,fn=lambda *_:'ok')
        self.assertTrue(high['decision']['paid_spread'])

    def test_repeat_billing_inspection(self):
        from examples.census_study import evaluate,inspect
        group = evaluate(423,('sparseExact',),(480,),
                         designs_to_test=('confirm','census'),confirm=True)
        for row in group:
            inspect(row)
            with self.assertRaises(ValueError):
                inspect(dict(row,paid_finish=1))
            with self.assertRaises(ValueError):
                inspect(dict(row,paid_confirm=500))

    def test_resume_before_second_observation(self):
        from examples.census_demo import fixture, request
        from quality_engine.campaign import Adapter, audit
        calls = []
        def run(i,x):
            calls.append(i)
            return fixture(i,x)
        adapter = Adapter('options','v1','none',run)
        task = request('confirm15')
        with TemporaryDirectory() as folder:
            root = Path(folder)/'audit'
            self.assertEqual(audit(task,adapter,root,stop_after=128)['status'],'PAUSED')
            result = audit(task,adapter,root,resume=True)
            self.assertEqual(result,audit(task,adapter,root,resume=True))
            self.assertEqual(result['decision']['census'],'confirm')
            self.assertEqual(result['costs']['calls'],len(calls))
