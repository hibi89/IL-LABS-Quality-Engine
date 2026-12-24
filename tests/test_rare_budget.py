from unittest import TestCase

from examples.rare_budget import bound, evaluate
from quality_engine.sampling import sample


class RareCosts(TestCase):
    def test_upper_bound(self):
        self.assertEqual(bound(1,6,0),0)
        self.assertEqual(bound(1,6,64),1)
        self.assertAlmostEqual(bound(20,10,640),64/1025)
        with self.assertRaises(ValueError):
            bound(20,0,1)

    def test_defer_and_complete(self):
        calls = []
        def observe(j,m):
            calls.append((j,m))
            return ('error:X',(),()) if not j else ('ok',(),())
        r = sample(observe,3,6,192,followup=64)
        self.assertEqual(len(set(calls)),192)
        self.assertEqual(sum(j==0 for j,m in calls[:129]),1)
        self.assertEqual(r['per_block'],[64]*3)

    def test_fixed_full(self):
        rows = evaluate(11)
        self.assertEqual(len(rows),44)
        for row in rows:
            if row['budget']==1300:
                self.assertEqual(row['found'],20)
                self.assertIsNotNone(row['at95'])
