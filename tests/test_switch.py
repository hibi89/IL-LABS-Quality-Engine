from itertools import combinations
from unittest import TestCase

from quality_engine.sampling import proposals,sample,_cyclic
from examples.switch import evaluate


class Cyclic(TestCase):
    def test_all_triples_and_quadruples(self):
        for d in range(5,12):
            self.assertEqual(len(_cyclic(d)),22 if d==5 else 24)
            for seed in (-21,812,15152):
                masks = proposals(d,'cyclic',seed,24)
                self.assertEqual(masks[:12],proposals(d,'cyclic',seed,12))
                for width,n in ((3,12),(4,24)):
                    for axes in combinations(range(d),width):
                        pattern = sum(1<<i for i in axes)
                        self.assertEqual(len({m&pattern for m in masks[:n]}),1<<width)

    def test_no_guarantee_beyond_supported_dimensions(self):
        for d in (2,3,4,12):
            with self.assertRaises(ValueError):
                _cyclic(d)
            cap = min(1<<d,13)
            self.assertEqual(proposals(d,'cyclic',0,cap),proposals(d,'projection',0,cap))

    def test_exhaustive_with_signal_changes(self):
        for method in ('projection','cyclic'):
            for sweep in (0,1,12):
                seen = set()
                def observe(i,m):
                    self.assertNotIn((i,m),seen)
                    seen.add((i,m))
                    if i==0:
                        key = 'error:'+str(m%2)
                        return key,(key,),()
                    return ('rejected',(),()) if m==11 else ('ok',(),())
                r = sample(observe,4,6,256,method=method,hull=True,diversity=True,sweep=sweep)
                self.assertEqual(len(seen),256)
                self.assertTrue(r['multiple'])
                self.assertEqual(r['per_block'],[64]*4)

    def test_sweep_cost_and_bias(self):
        def ok(*args):
            return 'ok',(),()
        for cap in (1,12):
            r = sample(ok,5,6,5*cap+10,hull=True,diversity=True,sweep=cap)
            self.assertEqual(r['per_block'],[cap+10,cap,cap,cap,cap])
        for invalid in (13,-1,True,'one'):
            with self.assertRaises(ValueError):
                sample(ok,5,6,12,hull=True,diversity=True,sweep=invalid)
        with self.assertRaises(ValueError):
            sample(ok,5,6,12,sweep=1)
        with self.assertRaises(ValueError):
            sample(ok,5,6,12,sweep=1,hull=True,diversity=True,lookahead=2)

    def test_reference_labels_remain_evaluator_only(self):
        data = evaluate(1200)
        self.assertEqual(len(data),408)
        self.assertEqual({r['total'] for r in data if r['mode']=='sparse'},{4})
        self.assertTrue(all(r['found']<=r['total']==r['feasible'] for r in data))
