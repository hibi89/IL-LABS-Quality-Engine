from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.change_study import project
from quality_engine.change_adapter import Target
from quality_engine.change_history import timeline
from quality_engine.change_plan import make_plan, preview
from quality_engine.change_run import run, verify
from quality_engine.contracts import digest


class Extension(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = dict(project("auto"), axes=list("ABC"), mandatory=["probe.0"])
        self.oracle = dict(schema="qe-oracle/1", spec_id=digest(self.spec), version="r1",
                           source="rules", rules=[dict(id="fee", field="code", flow="probe",
                                                       expected=0)])
        self.calls = Counter()
        self.failure = None

        def response(job, timeout):
            self.calls[job["case"]] += 1
            return dict(code=int(job["case"] == self.failure))
        self.targets = [Target("stable", "v1", response)]

    def check(self, output, **kwargs):
        return run(self.spec, self.oracle, self.targets, self.root/output, budget=8, **kwargs)

    def test_controls_repeat_but_extras_do_not(self):
        a, b, c = self.root/"a", self.root/"b", self.root/"c"
        first = self.check("a")
        self.assertIsNone(first["progress"])
        preflight = preview(make_plan(self.spec, self.oracle, self.targets, budget=8, extend=a))
        self.assertEqual(preflight["previously_seen"], 4)
        self.assertEqual(self.calls.total(), 8)
        paused = self.check("b", extend=a, stop_after=3)
        self.assertEqual(paused["verdict"], "PAUSED")
        second = self.check("b", extend=a, resume=True, expect_scope=preflight["scope_id"])
        self.assertEqual(second["progress"]["new"], 2)
        third = self.check("c", extend=b)
        self.assertEqual(third["progress"]["visited"], 8)
        self.assertEqual(third["progress"]["calls"], self.calls.total())
        self.assertEqual(self.calls.total(), 24)
        self.assertEqual(sorted(self.calls.values()), [2]*6 + [6,6])
        self.assertEqual(self.calls["probe.0"], 6)
        self.assertEqual(len(third["unmeasured"]), 4)
        self.assertEqual(third["counts"], {"pass": 4})
        self.assertTrue(timeline([verify(x) for x in [a,b,c]])["continuous"])
        self.assertFalse(timeline([verify(x) for x in [a,c]])["continuous"])
        self.assertFalse(timeline([verify(b)])["continuous"])
        with self.assertRaisesRegex(ValueError, "no unseen input"):
            self.check("d", extend=c)
        self.assertEqual(self.calls.total(), 24)

    def test_changed_scope_and_tamper_refused_before_callbacks(self):
        self.check("a")
        a = self.root/"a"
        for changes in (dict(seed=10), dict(effort="triage"), dict(policy="random"),
                        dict(shrink=3), dict(independent_count=0), dict(replay=["probe.0"])):
            with self.assertRaises(ValueError):
                self.check("b", extend=a, **changes)
        with self.assertRaises(ValueError):
            run(self.spec, self.oracle, [Target("other", "v1", self.targets[0].call)],
                self.root/"b", budget=8, extend=a)
        with self.assertRaises(ValueError):
            run(self.spec, dict(self.oracle, version="changed"), self.targets, self.root/"b",
                budget=8, extend=a)
        (a/"final/ci.md").write_text("modified")
        with self.assertRaises(ValueError):
            self.check("b", extend=a)
        self.assertFalse((self.root/"b").exists())
        self.assertEqual(self.calls.total(), 8)

    def test_prior_failure_cannot_be_left_behind(self):
        self.failure = "probe.0"
        r = self.check("a")
        self.assertEqual(r["verdict"], "HOLD")
        self.failure = None
        with self.assertRaisesRegex(ValueError, "stable passing run"):
            self.check("b", extend=self.root/"a")
        self.assertEqual(self.calls.total(), 8)

    def test_unchanged_control_hits_but_drift_in_an_old_extra_can_hide(self):
        first = self.check("a")
        self.failure = first["cases"][-1]["id"]
        self.assertEqual(self.check("b", extend=self.root/"a")["verdict"], "PASS")
        self.assertEqual(self.check("fresh")["verdict"], "HOLD")
        self.failure = "probe.0"
        self.assertEqual(self.check("c", extend=self.root/"b")["verdict"], "HOLD")
