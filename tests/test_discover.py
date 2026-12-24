from pathlib import Path
import json
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.__main__ import main
from quality_engine.discover import audit, discover


class Discovery(TestCase):
    def setUp(self):
        self.rows = [dict(x=i, y=i*i, z=i+i*i, tags=[i, i+1]) for i in range(1, 10)]

    def test_generalizes(self):
        rules = discover(self.rows)
        self.assertEqual(discover(self.rows[::-1]), rules)
        self.assertFalse(audit(rules, dict(x=20, y=400, z=420, tags=[]))['alerts'])
        self.assertTrue(audit(rules, dict(x=20, y=400, z=419))['structural_alerts'])
        self.assertTrue(audit(rules, dict(tags=[3, 3]))['alerts'])
        self.assertEqual(audit(rules, {})['checked'], 0)

    def test_counterexample_and_sparse(self):
        self.rows[-1]['z'] += 1
        self.assertFalse(any(r.kind == 'sum' for r in discover(self.rows)))
        self.assertEqual(discover(self.rows[:2]), ())
        self.assertFalse(discover([{'x': i, 'y': i, 'z': 0} for i in range(20)]))

    def test_rounded_product_and_offset(self):
        rows = [dict(a=str(i)+'.5', b=2*i+1, c=i*i+i, d=i*i+i+1) for i in range(1,10)]
        rules = discover(rows)
        self.assertTrue(any(r.kind == 'rounded_product' for r in rules))
        self.assertTrue(audit(rules, dict(a='-1.5', b=3, c=-3, d=-1))['alerts'])
        self.assertFalse(audit(rules, dict(a='-1.5', b=3, c=-3, d=-2))['alerts'])

    def test_categories_and_unknown(self):
        rows = [dict(a=k, b=k.upper()) for k in 'aaabbb']
        rules = discover(rows)
        self.assertTrue(audit(rules, dict(a='a', b='C'))['mapping_alerts'])
        self.assertEqual(audit(rules, dict(a='c', b='C'))['checked'], 0)
        self.assertFalse(audit(rules, dict(a=' a ', b='A'))['alerts'])

    def test_weak_sequence(self):
        rules = discover([dict(t=[v]) for v in range(7)])
        self.assertTrue(audit(rules, dict(t=[1,1]))['weak_list_alerts'])
        self.assertFalse(discover([dict(t=[1,1])] * 7))

    def test_invalid(self):
        for batch in ([], [None], [dict.fromkeys(map(str,range(65)))], 'xx'):
            with self.assertRaises(ValueError):
                discover(batch)

    def test_cli(self):
        with TemporaryDirectory() as d:
            p = Path(d)
            (p/'ref').write_text(json.dumps(self.rows))
            (p/'new').write_text('[{"x":1,"y":1,"z":5},{}]')
            self.assertEqual(main(['discover',str(p/'ref'),str(p/'new'),'--out',str(p/'out')]),0)
            report = json.loads((p/'out/discovery.json').read_bytes())
            self.assertEqual(report['scope'], 'advisory_only')
            self.assertTrue(report['rows'][0]['alerts'])
            self.assertFalse(report['rows'][1]['checked'])
