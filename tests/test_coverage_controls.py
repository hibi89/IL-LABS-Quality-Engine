from unittest import TestCase
from examples.coverage_controls import experiment


class Controls(TestCase):
    def test_positive_negative_missing_and_wrong_contract(self):
        r = experiment([16999])["results"]
        self.assertEqual(r["clean"]["tn"],256)
        self.assertIsNone(r["clean"]["precision"])
        self.assertEqual(r["mutant"]["tp"],64)
        self.assertEqual(r["mutant"]["tn"],192)
        self.assertGreater(r["missing"]["missing_positive"],0)
        self.assertLess(r["missing"]["confirmed"],100)
        self.assertEqual(r["biased"]["fpr"],50)
