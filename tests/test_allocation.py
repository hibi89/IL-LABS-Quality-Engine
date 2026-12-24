from unittest import TestCase
from quality_engine.allocation import allocate, dynamic, Window


class Allocation(TestCase):
    def test_shift_and_expiry(self):
        w = Window('ab', 20)
        choices = []
        for t in range(120):
            choice = w.choose()
            choices.append(choice)
            w.update(choice, int(choice == ('a' if t < 60 else 'b')), 1)
        self.assertGreater(choices[:60].count('a'), 45)
        self.assertGreater(choices[-40:].count('b'), 30)
        self.assertEqual(w.count.total(), 20)

    def test_cost_and_invalid(self):
        w = Window('ab')
        w.update('a', 1, 8)
        w.update('b', .5, 1)
        self.assertEqual(w.choose(),'b')
        for cost in (False, 0, -1, float('inf')):
            with self.assertRaises(ValueError):
                w.update('b', .1, cost)
        with self.assertRaises(ValueError):
            allocate(lambda *_: self.fail(), 5, 6, 321)
        with self.assertRaises(ValueError):
            Window('ab',1)

    def test_reclaim(self):
        def observe(j,m):
            return ('error:E',('error:E',),()) if j==0 else ('rejected',(),())
        rebalance = allocate(observe,4,6,100,cost=lambda j,m,s:j+1)
        uniform = allocate(observe,4,6,100,reclaim=False)
        self.assertEqual(uniform['per_block'], [25]*4)
        self.assertGreater(rebalance['per_block'][0], 0)
        self.assertLess(rebalance['per_block'][0], 25)
        self.assertEqual(rebalance['units'],sum(j+1 for j,*_ in rebalance['trace']))
        self.assertEqual(rebalance['first_errors'],{0:1})

    def test_live(self):
        calls = []
        def run(i,x):
            calls.append(i)
            return dict(flag=x['a'])
        rows = [dict.fromkeys('abcd',False) for _ in range(4)]
        result = dynamic(run,rows,4,4,7,68)
        self.assertEqual(len(calls),68)
        self.assertEqual(len(set(t[:2] for t in result['trace'])),64)
        self.assertEqual(result,dynamic(run,rows,4,4,7,68))
