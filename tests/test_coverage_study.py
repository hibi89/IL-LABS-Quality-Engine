import unittest
from examples.coverage_study import proposal


class Counterexample(unittest.TestCase):
    def test_misses(self):
        for key,distance,hits in [("G",2,0),("R",3,0),("M",2,1),("M",3,1)]:
            triggers = {p for p in range(16) if p.bit_count() == distance}
            probes = {m&15 for m in proposal(key,812,8,True)}
            self.assertEqual(len(triggers & probes),hits)
            self.assertTrue(triggers-probes)

    def test_extension(self):
        for cap in (12,16):
            rows = proposal("R",812,cap,True)
            self.assertEqual(len(rows),cap)
            self.assertEqual({m&15 for m in rows},
                             {p for p in range(16) if cap==16 or p.bit_count()!=3})
