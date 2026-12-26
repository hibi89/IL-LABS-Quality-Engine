from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.refund_check import EXPECTED, SEED, orders, pair, protocol, refund
from quality_engine.change_run import run, verify
from quality_engine.change_spec import validate, values


class PartialReturn(TestCase):
    def setUp(self):
        self.spec, self.rules = protocol()
        self.inputs = {c.mask: values(self.spec, c) for c in validate(self.spec).values()}

    def test_exhaustive_truth_and_same_amount_different_policy(self):
        amounts = self.rules["rules"][0]["expected"]
        self.assertEqual([amounts[m] for m in [2, 3, 7, 15, 19]], [4000, 3500, 3300, 4000, 4000])
        for build, expected in EXPECTED.items():
            self.assertEqual([m for m, x in self.inputs.items() if refund(x, build) != amounts[m]],
                             expected)

    def test_reversal_only_perturbs_supplemental_checks(self):
        normal = {m: refund(x, "clean") for m, x in self.inputs.items()}
        for seed in (SEED, SEED+149):
            paths = orders(self.spec, seed, normal)
            self.assertEqual(len({tuple(p[:5]) for p in paths.values()}), 1)
            self.assertEqual(paths["guided"][:4], [0, 2, 3, 7])
            self.assertEqual(paths["guided"][5:][::-1], paths["reversed"][5:])
            for masks in paths.values():
                self.assertEqual(sorted(masks), list(range(32)))

    def test_wrong_terms_and_missing_reference(self):
        signals = []
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                run(dict(self.spec, input_version="future"), self.rules,
                    pair("rewrite", signals), root/"different")
            self.assertFalse(signals)
            result = run(self.spec, None, pair("rewrite", signals), root/"missing",
                         budget=16, independent_count=0)
            self.assertEqual(result["verdict"], "INCOMPLETE")
            self.assertEqual(result["counts"], {"unknown": 3, "review": 1})
            self.assertFalse(result["mandatory_ok"])
            self.assertEqual(verify(root/"missing")[1], result)
            result = run(self.spec, self.rules, pair("rewrite", []), root/"protected",
                         budget=16, independent_count=0, effort="triage")
            self.assertEqual(result["verdict"], "HOLD")
            self.assertEqual(result["counts"], {"pass": 3, "regression": 1})
            self.assertEqual(result["phases"], {"mandatory": 16})
            self.assertFalse(result["sampled"])
