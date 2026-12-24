from unittest import TestCase

from examples.paired import synthetic, summarize, CORE
from quality_engine.sampling import METHODS, proposals, sample, sampled
from quality_engine.interactions import projections


class Screens(TestCase):
    def test_bijections(self):
        for d in (2,6,10):
            for method in METHODS:
                seq = proposals(d,method,31,min(1<<d,64))
                self.assertEqual(len(set(seq)), min(1<<d,64))
                self.assertTrue(all(0<=x<1<<d for x in seq))

    def test_coverage(self):
        seq = proposals(6,'projection',4,32)
        self.assertEqual(len(set().union(*(projections(m,6,3) for m in seq))),160)

    def test_paid_once(self):
        for method in METHODS:
            seen = set()
            def observe(j,m):
                self.assertNotIn((j,m),seen)
                seen.add((j,m))
                return ('error:T',('error:T',),()) if not j else ('ok',(),(m&1,))
            r = sample(observe,3,6,192,method=method)
            self.assertEqual(len(seen),192)
            self.assertEqual(r['per_block'],[64]*3)
        with self.assertRaises(ValueError):
            sample(lambda *_:self.fail(),1,13,1)

    def test_pairs(self):
        raw = synthetic(7,6,'mixed',CORE)
        self.assertEqual(len(raw),40)
        groups = list(summarize(raw))
        self.assertTrue(all(row['total']==20 and row['half95'] is None for row in groups))
        with self.assertRaises(ValueError):
            list(summarize(raw+raw))
        self.assertEqual(next(row['pilot'] for row in raw if row['method']=='10'),0)

    def test_integration(self):
        rows = [dict.fromkeys('abcdef',False) for _ in range(4)]
        def run(i,data):
            if data['a'] and data['c']:
                raise ArithmeticError()
            return {'b':data['b']}
        out = sampled(run,rows,budget=180)
        self.assertTrue(out['hits'])
        self.assertEqual(out['calls'],180)
        self.assertFalse(any(h['complete'] for h in out['hits']))

    def test_diversity_requires_distinct_observed_errors(self):
        def errors(j,m):
            flags = ('error:A','error:B') if j==0 else ()
            return ('error:A' if flags else 'ok'),flags,()
        report = sample(errors,3,6,96,diversity=True)
        self.assertTrue(report['multiple'])
        same = sample(lambda i,m:('error:A',('error:A','error:A'),()),
                      3,6,96,diversity=True)
        self.assertFalse(same['multiple'])
        self.assertEqual(sum(report['per_block']),96)

    def test_hull_controls(self):
        from quality_engine.sampling import contradictory
        points = {3:('error:X',()), 6:('error:X',()), 2:('rejected',()), 0:('ok',())}
        self.assertFalse(contradictory(points))
        points[2] = ('ok',())
        self.assertTrue(contradictory(points))
