import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.sqlite_pilot import collect
from quality_engine.adapter import capture
from quality_engine.contracts import Invalid, read
from quality_engine.demo import simulate
from quality_engine.evaluate import evaluate, event, summarize
from quality_engine.plan import build
from quality_engine.report import render

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.spec = read(EXAMPLES / "pilot.json")
        self.plan = build(self.spec)

    def test_replay_cases(self):
        plan = self.plan
        replay = [j for j in plan.jobs if j["id"].startswith("ledger.replay/")]
        self.assertEqual(len(replay), 12)
        sequences = {"".join(e["id"] for e in row["input"]["events"]) for row in replay}
        self.assertEqual(len(sequences), 12)
        self.assertTrue(all(sorted(s) == list("AABC") for s in sequences))
        self.assertEqual(plan.oracle["ledger.return/0001"]["expect"]["net"], 66)
        self.assertEqual(plan.oracle["ledger.same_units/0001"]["expect"]["net"], 106)
        self.assertEqual(plan.oracle["ledger.conflict/0001"]["expect"]["state"], "conflict")
        self.assertNotIn('"expect"', json.dumps(plan.request()))

    def test_scoped_oracle_and_fingerprint(self):
        p = self.plan
        self.assertEqual(build(self.spec).fingerprint, p.fingerprint)
        self.spec["scenes"][0]["facts"]["days"] = 999
        changed = build(self.spec)
        self.assertNotEqual(p.fingerprint, changed.fingerprint)
        self.assertEqual(p.jobs, changed.jobs)
        with self.assertRaises(Invalid):
            evaluate(changed, simulate(p.request()), "r4")

    def test_empty_duplicate_or_malformed(self):
        with self.assertRaises(Invalid):
            build({"schema": 1, "project": "empty"})
        self.spec["scenes"].append(self.spec["scenes"][0])
        with self.assertRaises(Invalid):
            build(self.spec)
        for qty in [False, -1, 0, "1"]:
            with self.assertRaises(Invalid):
                build({"schema": 1, "project": "x", "ledger": {
                    "lots": {"A": qty, "B": 1}, "replay": "A", "return_units": 1}})

    def test_strict_json(self):
        with TemporaryDirectory() as folder:
            raw = Path(folder) / "data.json"
            for text in ['{"id":1,"id":2}', "NaN", "1e500", "Infinity", '"\\ud800"']:
                raw.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read(raw)

    def test_real_sqlite_distinct_pitfall(self):
        plan = build(read(EXAMPLES / "receipts.json"))
        report = evaluate(plan, collect(plan.request()), "by-event")
        self.assertEqual(report["history"][0]["counts"]["FAIL"], 1)
        self.assertEqual(report["history"][-1]["fixed"], ["ledger.same_units/0001"])
        self.assertEqual(report["verdict"], "PASS")


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.plan = build(read(EXAMPLES / "pilot.json"))
        self.evidence = simulate(self.plan.request(), True)
        self.final = self.evidence["runs"][-1]["observations"]

    def check(self):
        return evaluate(self.plan, self.evidence, "r5")

    def test_repaired(self):
        report = self.check()
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["motion"]["state"], "AT_TARGET")
        self.assertEqual(report["history"][-1]["counts"]["PASS"], 39)
        self.assertEqual(len(report["history"][-1]["fixed"]), 12)

    def test_regression_scale_and_recurrence(self):
        self.evidence["runs"].pop()
        report = evaluate(self.plan, self.evidence, "r4")
        last = report["history"][-1]
        self.assertEqual(report["verdict"], "HOLD")
        self.assertEqual(report["motion"]["state"], "AWAY")
        self.assertEqual(len(last["regressions"]), 12)
        self.assertEqual(len(last["recurrences"]), 6)
        self.assertEqual(last["parts"]["ledger"]["score"], 80)
        self.assertEqual(last["parts"]["ledger"]["requirements"], 5)
        ui = next(r for r in report["details"] if r["id"] == "scene.active/0001")
        self.assertAlmostEqual(ui["cosine"], 1)
        self.assertEqual(set(ui["issues"]), {"wrong_facts", "outside_band"})

    def test_missing_is_not_a_pass(self):
        self.final.pop(0)
        r = self.check()
        self.assertEqual(r["verdict"], "HOLD")
        self.assertEqual(r["history"][-1]["counts"]["NOT_RUN"], 1)
        self.assertEqual(r["history"][-1]["lost_evidence"], ["ledger.total/0001"])
        self.assertEqual(r["motion"]["state"], "INCOMPLETE")

    def test_critical_failure_even_when_above_threshold(self):
        rows = [{"part": "a", "requirement": str(i), "status": "FAIL" if i == 1 else "PASS"}
                for i in range(20)]
        s = summarize(rows)
        self.assertEqual(s["mean"], 95)
        self.assertTrue(s["threshold_met"])
        self.assertEqual(s["verdict"], "HOLD")

    def test_mismatched_revision(self):
        with self.assertRaises(Invalid):
            evaluate(self.plan, self.evidence, "r3")
        self.evidence["runs"][0]["revision"] = "r5"
        with self.assertRaises(Invalid):
            self.check()

    def test_duplicate_and_unknown(self):
        self.final[0]["id"] = self.final[1]["id"]
        with self.assertRaises(Invalid):
            self.check()
        self.final[0]["id"] = "invalid/01"
        with self.assertRaises(Invalid):
            self.check()

    def test_boolean_is_not_one(self):
        row = next(o for o in self.final if o["id"] == "check.scope/0001")
        row["value"]["visible"] = 1
        self.assertEqual(self.check()["verdict"], "HOLD")

    def test_missing_metric_and_negative_metric(self):
        metrics = self.final[-1]["value"]["metrics"]
        for value in [False, -1]:
            metrics["gap_px"] = value
            with self.assertRaises(Invalid):
                self.check()
        del metrics["gap_px"]
        with self.assertRaises(Invalid):
            self.check()

    def test_adapter_errors(self):
        def crash(data):
            if "scene" in data:
                raise TimeoutError()
            raise RuntimeError("private payload")
        self.evidence["runs"][-1] = capture(self.plan.request(), "r5", crash)
        r = self.check()
        self.assertEqual(r["history"][-1]["counts"]["FAIL"], len(self.plan.jobs))
        self.assertNotIn("private payload", json.dumps(r))

    def test_report_minimization(self):
        self.final[0]["value"] = "<script>private-payload</script>"
        report = self.check()
        html = render(report)
        self.assertIn("ledger.total/0001", html)
        self.assertNotIn("private-payload", html + json.dumps(report))
        self.assertNotIn("<script", html)
        export = event(report)
        self.assertNotIn("details", export)
        self.assertEqual(export["scope"], "local_only")
        self.assertEqual(export["verdict"], "HOLD")
