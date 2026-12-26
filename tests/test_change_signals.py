"""Independent fields and readable checks survive failures elsewhere in the scenario."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.change_adapter import Target
from quality_engine.change_demo import shop, target
from quality_engine.change_run import run, verify
from quality_engine.contracts import digest


class Signals(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        spec, oracle = shop()
        spec.update(axes=["lost", "retry"], flows=spec["flows"][:1], mandatory=["order.3"])
        oracle.update(spec_id=digest(spec), rules=oracle["rules"][:2])
        self.spec, self.oracle = spec, oracle

    @staticmethod
    def noisy(build, qty, field="stock"):
        base = target(build)
        values = iter((8, 9))
        def callback(job, timeout):
            result = base.call(job, timeout)
            if job["op"] == "read":
                result["orders"] = qty
                result[field] = next(values)
            return result
        return Target(build, "mixed-v1", callback)

    def check(self, name, *builds):
        result = run(self.spec, self.oracle, builds, self.root/name, budget=16,
                     replay=["order.3"])
        self.assertEqual(result, verify(self.root/name)[1])
        return result

    def test_stable_rule_failure_survives_unrelated_noise(self):
        result = self.check("candidate", target("stable"), self.noisy("duplicate", 2))
        self.assertEqual(result["verdict"], "HOLD")
        row, = result["cases"]
        self.assertEqual(row["failed"], ["ORDER-01"])
        self.assertEqual(row["state"], "regression")
        self.assertEqual(row["stability"], ["stable", "flaky"])
        self.assertEqual(row["unstable_fields"], [[], ["stock"]])
        report = (self.root/"candidate/final/report.html").read_text(encoding="utf8")
        self.assertIn("반복값 변동", report)
        self.assertFalse(result["mandatory_ok"])

    def test_unstable_baseline_cannot_certify_repairs(self):
        result = self.check("repair", self.noisy("duplicate",2), target("patched"))
        self.assertEqual(result["verdict"], "INCOMPLETE")
        self.assertEqual(result["counts"], {"flaky": 1})
        known = self.check("known", self.noisy("duplicate",1,"orders"), target("returned"))
        self.assertEqual(known["cases"][0]["existing"], ["STOCK-01"])
        self.assertEqual(known["cases"][0]["unclassified"], ["ORDER-01"])
        self.assertFalse(known["cases"][0]["introduced"])
        changed = self.check("variable", self.noisy("stable",1,"orders"), target("returned"))
        self.assertEqual(changed["cases"][0]["state"], "regression")
        self.assertEqual(changed["cases"][0]["introduced"], ["STOCK-01"])
        self.assertEqual(changed["cases"][0]["unclassified"], ["ORDER-01"])

    def test_reduction_cannot_replace_a_symptom_with_a_different_value(self):
        spec, rules = shop()
        spec.update(flows=spec["flows"][1:], mandatory=["quote.3"])
        rules.update(spec_id=digest(spec), rules=rules["rules"][-1:])
        def invoke(job, limit):
            return dict(total=110 if job["case"] == "quote.3" else 122)
        result = run(spec, rules, [Target("test","1",invoke)], self.root/"reduce",
                     independent_count=0, shrink=6, budget=8)
        reduction, = result["reductions"]
        self.assertEqual(reduction["reduced"], "quote.3")
        self.assertEqual(set(reduction["tried"]), {"quote.1", "quote.2"})

    def test_reset_failure_skips_more_writes_but_reads_remaining_inputs(self):
        spec, oracle = shop()
        spec.update(mandatory=["order.0", "order.3"])
        spec["flows"].append(dict(spec["flows"][0], id="other"))
        oracle["spec_id"] = digest(spec)
        ops = []
        t = target("reset-error")
        def callback(job, timeout):
            ops.append(job["op"])
            return t.call(job, timeout)
        result = run(spec, oracle, [Target("broken","1",callback)], self.root/"read",
                     independent_count=0, budget=24)
        self.assertEqual(result["verdict"], "INCOMPLETE")
        self.assertFalse(result["mandatory_ok"])
        self.assertIn("order.3", result["mandatory_missing"])
        self.assertEqual(ops.count("reset"), 1)
        self.assertNotIn("action", ops)
        self.assertGreater(ops.count("query"), 0)
        self.assertEqual(verify(self.root/"read")[1], result)
