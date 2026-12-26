from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.change_study import METHODS, blind_check, order, project, policy
from examples.change_confirmation_study import confirmation, controls
from quality_engine.change_adapter import Target
from quality_engine.change_demo import shop, target
from quality_engine.change_order import flag_order
from quality_engine.change_plan import make_plan, strategy
from quality_engine.change_select import search
from quality_engine.change_spec import validate
from quality_engine.change_run import run, verify
from quality_engine.contracts import digest


class Orders(TestCase):
    def test_historical_confirmation_entrypoints_stay_separate(self):
        from examples import confirmation_study, change_confirmation_study, paired_costs
        self.assertEqual(confirmation_study.REPS, range(6600, 6900))
        self.assertIs(paired_costs.REPS, confirmation_study.REPS)
        self.assertTrue(callable(confirmation_study.summary))
        self.assertTrue(callable(confirmation_study.evaluate))
        self.assertTrue(callable(change_confirmation_study.paired))
        self.assertIsNot(confirmation_study, change_confirmation_study)

    def test_complement_handles_every_first_state_but_not_every_interaction(self):
        spec, _ = shop()
        spec["flows"] = spec["flows"][:1]
        spec["mandatory"] = []
        cases = validate(spec)
        for cid, first in cases.items():
            visited = []
            def stop(case, reason):
                visited.append(case.mask)
                return None
            search(spec, cases, "explore", 0, {cid: ("ok", (), 0)}, stop)
            self.assertEqual(visited, [first.mask ^ 15])
            # A two-bit XOR can remain unchanged under joint inversion.
            self.assertEqual((first.mask & 3).bit_count() % 2, (visited[0] & 3).bit_count() % 2)
        spec["flows"][0]["exclude"] = [15]
        visited = []
        search(spec, validate(spec), "explore", 0, {"order.0": ("ok", (), 0)}, stop)
        self.assertEqual(visited[0].bit_count(), 3)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = project("auto")
        self.rules = dict(schema="qe-oracle/1", spec_id=digest(self.spec), version="1",
                          source="checks", rules=[dict(id="R1", flow="probe", field="code", expected=0)])

    def probe(self, name, fn, **options):
        visits = Counter()
        def callback(job, limit):
            m = int(job["case"].split(".")[-1])
            visits[m] += 1
            return dict(code=fn(m, visits[m]))
        return run(self.spec, self.rules, [Target("trial","v1",callback)], self.root/name, **options)

    def test_full_order_and_complement(self):
        for d in range(2, 9):
            full = (1 << d)-1
            for seed in (0, 1):
                start = flag_order(d, seed, "enabled")
                self.assertEqual(len(set(start)), full+1)
                self.assertEqual(flag_order(d, seed, "disabled"), tuple(full ^ m for m in start))
                self.assertEqual(sorted(flag_order(d, seed)), list(range(full+1)))
        blind_check()

    def test_control_and_tier_budget(self):
        rows = order("auto", 75000, lambda m: 0, cap=31)
        for effort in ("strict", "triage"):
            for cap in (8, 12, 16):
                name = effort+str(cap)
                r = self.probe(name, lambda *_: 0, seed=75000, effort=effort, budget=2*cap)
                expected = controls(effort, cap)
                self.assertEqual([c["mask"] for c in r["cases"]], rows[:expected["distinct"]])
                self.assertEqual(len(r["sampled"]), expected["once"])
                self.assertEqual(r["repeated_coverage"]["probe"]["observed"], expected["repeated"])
                self.assertEqual(verify(self.root/name)[1], r)
                self.assertLessEqual(r["costs"]["calls"], 2*cap)

    def test_true_hit_and_second_observation_only(self):
        rows = order("auto", 75000, lambda m: 0, cap=31)
        for index in (1, 9, 10, 27):
            r = self.probe(str(index), lambda m, n: int(m == rows[index-1]), seed=75000,
                           effort="triage", budget=32)
            trial = next(c for c in r["cases"] if c["failed"])
            self.assertEqual(trial["first_call"]+1, confirmation(index, "triage"))
            self.assertEqual(trial["calls"], 2)
            self.assertEqual(r["verdict"], "HOLD")
        changes = lambda m, n: int(n == 2 and m == rows[1])
        r = self.probe("late", changes, seed=75000, effort="triage", budget=32)
        self.assertIn(f"probe.{rows[1]}", r["sampled"])
        self.assertNotIn("flaky", r["counts"])
        r = self.probe("late-strict", changes, seed=75000, effort="strict", budget=32)
        self.assertEqual(r["counts"]["flaky"], 1)

    def test_triage_cannot_sample_controls_or_unverified_rules(self):
        self.spec["mandatory"] = ["probe.0"]
        self.rules["spec_id"] = digest(self.spec)
        r = self.probe("fixed", lambda *_: 0, effort="triage", budget=16)
        self.assertEqual([c["calls"] for c in r["cases"][:2]], [2,2])
        self.rules = None
        r = self.probe("unverified", lambda *_: 0, effort="triage", budget=16)
        self.assertFalse(r["sampled"])
        self.assertEqual(r["verdict"], "INCOMPLETE")
        spec, rules = shop()
        r = run(spec, rules, [target("stable")], self.root/"state", effort="triage")
        self.assertTrue(all(c["flow"] != "order" or c["state"] != "sampled" for c in r["cases"]))

    def test_product_dispatch_and_rejections(self):
        t = [target("stable")]
        self.assertEqual(strategy(make_plan(self.spec, None, t)), "auto")
        self.assertEqual(strategy(make_plan(project("enabled"), None, t)), "explore")
        self.assertEqual(strategy(make_plan(*shop(), t)), "explore")
        for method in METHODS:
            self.assertEqual(strategy(make_plan(project(method), None, t, policy=policy(method))),
                             policy(method))
        self.spec["flows"][0]["emphasis"] = "unapproved"
        with self.assertRaises(ValueError):
            make_plan(self.spec, None, t)
