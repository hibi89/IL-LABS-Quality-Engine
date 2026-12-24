import json
from copy import deepcopy
from unittest import TestCase

from quality_engine.adaptive import adaptive
from quality_engine.interactions import collect
from quality_engine.transfer import learn, prior, transfer


class TransferTests(TestCase):
    rows = [dict.fromkeys('abcdef', False) for _ in range(3)]

    @staticmethod
    def probe(i, row):
        return {'private_field': 'private_value' if row['a'] else 'other'}

    @classmethod
    def setUpClass(cls):
        cls.cubes, _ = collect(cls.probe, cls.rows)
        cls.base = adaptive(cls.probe, cls.rows)
        cls.history = learn(cls.cubes, cls.base['trace'])

    def test_no_product_fields(self):
        self.assertNotIn('private', json.dumps(self.history))
        self.assertEqual(self.history, learn(self.cubes, self.base['trace']))

    def test_bad_history(self):
        trace = self.base['trace']
        with self.assertRaises(ValueError):
            learn(self.cubes, trace + trace)
        j,m,a,s,f = trace[0]
        with self.assertRaises(ValueError):
            learn(self.cubes, [(j,m,a,'mismatch',f)])

    def test_cold(self):
        self.assertEqual(prior([[self.history]], 3), {})
        cold = transfer(self.probe, self.rows, [])
        self.assertEqual(cold.pop('initial_bias'), {})
        self.assertEqual(cold, self.base)

    def test_preflight(self):
        bad = deepcopy(self.history)
        bad['stats']['holes'] = [2,float('nan')]
        with self.assertRaises(ValueError):
            transfer(lambda *_: self.fail('called'), self.rows, [[bad]])

    def test_warm_start_and_cap(self):
        source = json.loads(json.dumps(self.history))
        warm = transfer(self.probe, self.rows, [[source]])
        self.assertNotEqual(warm['trace'], self.base['trace'])
        self.assertEqual(warm['calls'], self.base['calls'])
        self.assertEqual(source, self.history)
        full = transfer(self.probe, self.rows, [[source]], budget=195)
        self.assertEqual(len({x[:2] for x in full['trace']}), 192)
        self.assertEqual(full['trace'][:69], warm['trace'])

    def test_equal_product_weights(self):
        a = self.history
        b = deepcopy(a)
        b['stats']['rotation'] = [90,90]
        together = prior([[a,a,a],[b]], 6)
        for arm in together:
            self.assertAlmostEqual(together[arm], (prior([[a,a,a]],6)[arm]+prior([[b]],6)[arm])/2)
