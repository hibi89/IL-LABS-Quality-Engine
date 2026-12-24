from math import pi
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase

from quality_engine.__main__ import main
from quality_engine.interactions import (minimize, rotate, order, witnesses, collect,
                                         search, benchmark, blocks, minimal_signals)


class Interactions(TestCase):
    rows=[dict(a=False,b=False,c=False,d=False,e=False,f=False)]

    @staticmethod
    def simulated(i,x):
        if x['a'] and x['b'] and x['c']:
            raise ArithmeticError('synthetic')
        return dict(y='joint' if x['a'] and x['b'] else 'base',z=int(x['d'])*int(x['f']))

    def test_isometry(self):
        v=rotate([3,4,0],[(0,1,pi/2),(1,2,pi/4)])
        self.assertAlmostEqual(sum(x*x for x in v),25)
        self.assertAlmostEqual(v[0],-4)

    def test_orders(self):
        for m in ('random','pairwise','rotation','controlled_rotation','controlled_pairwise','by_degree','unrotated','layered'):
            a=order(6,m,23,64)
            self.assertEqual(sorted(a),list(range(64)))
            self.assertEqual(order(6,m,23,16),a[:16])
        with self.assertRaises(ValueError):
            order(6,'rotation',0,65)
        with self.assertRaises(ValueError):
            list(blocks(self.rows,1,9))

    def test_exact_even_without_monotonicity(self):
        self.assertEqual(minimize(15,lambda m:m in {15,7,8}),{'mask':8,'exact':True})
        self.assertFalse(minimize(7,lambda m:None if m==1 else m==7)['exact'])
        self.assertIsNone(minimize(1,lambda m:False)['mask'])

    def test_exhaustive(self):
        group,calls=collect(self.simulated,self.rows)
        self.assertEqual(calls,65)
        b=group[0]
        c=minimal_signals(b)
        self.assertEqual(len(c),1)
        self.assertEqual(c[0]['mask'].bit_count(),3)
        self.assertEqual({x['field'] for x in witnesses(b)},{'y','z'})
        self.assertTrue(all(x['mask'].bit_count()==2 for x in witnesses(b)))
        report=benchmark(group,budgets=[64],repeats=1)
        for r in report:
            self.assertEqual(r['triple_pct'],100)
            self.assertEqual(r['injection_pct'],100)
            self.assertEqual(r['mean_extra'],0)
            self.assertEqual(r['verified_pct'],100)

    def test_live_shrink(self):
        r=search(self.simulated,self.rows,budget=64)
        block=r['blocks'][0]
        hit,=block['hits']
        self.assertTrue(hit['minimal'])
        self.assertEqual({k for j,k in enumerate(block['changes']) if hit['mask']&(1<<j)},set('abc'))
        self.assertEqual(r['calls']['replay'],8)
        self.assertEqual(len(block['interactions']),2)

    def test_unstable(self):
        counter=[0]
        def once(i,x):
            if all(x.values()):
                counter[0]+=1
                if counter[0]==1:
                    raise RuntimeError
            return {}
        hit=search(once,self.rows,budget=64)['blocks'][0]['hits'][0]
        self.assertFalse(hit['minimal'])

    def test_cli_axes(self):
        with TemporaryDirectory() as d:
            p=Path(d)
            (p/'seeds').write_text(json.dumps(self.rows))
            self.assertEqual(main(['interaction-plan',str(p/'seeds'),'--out',str(p/'o')]),0)
            b=json.loads((p/'o/interactions.json').read_bytes())[0]
            self.assertEqual(len(b['masks']),16)
            self.assertEqual(set(b['axes']),set('abcdef'))

    def test_layered(self):
        from quality_engine.interactions import projections
        points=order(6,'layered',13,23)
        self.assertEqual(len(set().union(*(projections(x,6,3) for x in points))),160)
        self.assertEqual(sum(m.bit_count()==2 for m in points),15)
        self.assertEqual(points[-1],63)
