from copy import deepcopy
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.change_adapter import Target, from_recording
from quality_engine.change_demo import STAGES, shop, target, recording
from quality_engine.change_plan import make_plan, preview, scope_id
from quality_engine.change_registry import approve, receive, reviews
from quality_engine.change_report import events, unpack_replay
from quality_engine.change_run import run, verify
from quality_engine.change_select import POLICIES, search
from quality_engine.change_spec import validate, coverage
from quality_engine.contracts import digest, read


def stage(which):
    return [target(build) for build in STAGES[which]]


class Changes(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.s, self.o = shop()
        self.bank = self.root / "bank.sqlite"

    def check(self, name, builds, **options):
        return run(self.s, self.o, builds, self.root / name, **options)

    def test_scope_is_repeatable_and_enforced_before_any_callback(self):
        invoked = []
        adapter = Target("product", "a1", lambda job, limit: invoked.append(job))
        original = make_plan(self.s, self.o, [adapter])
        later = make_plan(self.s, self.o, [adapter], stamp="2026-12-26T00:00:00Z")
        scope = scope_id(original)
        self.assertEqual(scope, scope_id(later))
        self.assertNotEqual(digest(original), digest(later))
        for patches in (dict(budget=99), dict(effort="triage"), dict(policy="auto"),
                        dict(seed=121), dict(shrink=8), dict(independent_count=0),
                        dict(timeout_ms=29)):
            with self.assertRaisesRegex(ValueError, "preflight scope"):
                self.check("wrong", [adapter], expect_scope=scope, **patches)
        with self.assertRaisesRegex(ValueError, "preflight scope"):
            run(self.s, dict(self.o, version="v2"), [adapter], self.root/"wrong", expect_scope=scope)
        with self.assertRaisesRegex(ValueError, "preflight scope"):
            self.check("wrong", [Target("product", "a2", adapter.call)], expect_scope=scope)
        self.assertFalse(invoked)
        self.assertFalse((self.root/"wrong").exists())

    def test_detect_reduce_replay_repair_approve_repeat(self):
        bad = self.check("a", stage("broken"), budget=144, shrink=32)
        self.assertEqual(bad["verdict"], "HOLD")
        self.assertEqual(bad["reductions"][0]["reduced"], "order.3")
        self.assertEqual(sum(bad["phases"].values()), 144)
        self.assertEqual(verify(self.root/"a")[1], bad)
        with self.assertRaises(ValueError):
            approve(self.root/"a", self.bank, "order.3", "qa", "t1")
        rec = unpack_replay(read(self.root/"a/final/replay.json"))
        repaired = self.check("b", stage("repair"), replay=rec["cases"])
        self.assertEqual(repaired["verdict"], "PASS")
        self.assertEqual(repaired["counts"]["fixed"], len(rec["cases"]))
        self.assertGreaterEqual(repaired["counts"]["fixed"], 2)
        for added in (1, 0):
            receipt = approve(self.root/"b", self.bank, "order.3", "qa", "t1")
            self.assertEqual(receipt["added"], added)
        with self.assertRaises(ValueError):
            approve(self.root/"b", self.bank, "order.3", "qa", "t2")
        again = self.check("c", stage("again"), bank=self.bank, budget=32, independent_count=0)
        self.assertEqual(again["counts"], {"recurrence": 1, "pass": 2})
        self.assertFalse(again["mandatory_ok"])
        self.assertEqual(again["cases"][-1]["reason"], "approved")
        self.assertEqual(again["release"], "NOT_AUTHORIZED")
        self.assertEqual(again["cases"][-1]["calls"], 16)
        with self.assertRaises(ValueError):
            reviews(self.bank, self.s, dict(self.o, version="new"))

    def test_pin_is_not_dropped_when_budget_cannot_fit(self):
        self.s["mandatory"].append("order.3")
        self.o["spec_id"] = digest(self.s)
        r = self.check("tiny", stage("broken"), budget=16, independent_count=0)
        self.assertEqual(r["mandatory_missing"], ["order.3"])
        self.assertFalse(r["mandatory_ok"])
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(r["costs"]["calls"], 16)
        self.assertEqual(r["phases"], {"mandatory": 16})
        r = self.check("zero", stage("broken"), budget=1)
        self.assertEqual(r["costs"]["calls"], 0)
        self.assertEqual(r["verdict"], "INCOMPLETE")

    def test_unbound_changed_and_unknown(self):
        r = run(self.s, None, stage("broken"), self.root/"d", replay=["order.3"])
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(r["counts"], {"review": 1, "unknown": 2})
        self.assertFalse(r["mandatory_ok"])
        self.o["rules"][-1]["expected"][0] = None
        r = self.check("partial", stage("repair"), replay=["order.3"])
        self.assertEqual(r["counts"], {"unknown": 1, "pass": 1, "repair_pending": 1})
        self.assertEqual(r["verdict"], "INCOMPLETE")

    def test_existing_failure_and_candidate_only(self):
        r = self.check("both", [target("duplicate"), target("returned")], replay=["order.3"])
        self.assertEqual(r["counts"]["existing"], 1)
        r = self.check("one", [target("duplicate")], replay=["order.3"])
        self.assertEqual(r["counts"]["violation"], 1)
        self.assertNotIn("regression", r["counts"])

    def test_unstable_samples(self):
        r = self.check("flaky", stage("flaky"), replay=["order.3"])
        self.assertEqual(r["verdict"], "INCOMPLETE")
        self.assertEqual(r["counts"]["flaky"], 1)

    def test_failed_reset_blocks_actions_but_not_queries(self):
        calls = []
        def invoke(job, timeout):
            calls.append(job["op"])
            if job["op"] == "query":
                return {"total": 100}
            return {"stock": 0, "orders": 1}
        r = self.check("stop", [Target("r1", "v", invoke)], replay=["order.3"])
        self.assertEqual(calls, ["reset", "query", "query"])
        self.assertEqual(r["costs"]["calls"], 3)
        self.assertIn("reset_failed", r["stop"])
        self.assertFalse(r["mandatory_ok"])
        self.assertEqual(verify(self.root/"stop")[1], r)

    def test_timeout_and_trial_cost(self):
        import time
        calls = []
        def slow(job, left):
            calls.append(job["op"])
            time.sleep(.02)
            return {"orders": 0, "stock": 10}
        r = self.check("timeout", [Target("slow", "v", slow)], timeout_ms=5)
        self.assertEqual(calls, ["reset"])
        self.assertIn("timeout", r["stop"])
        self.assertEqual(r["costs"]["calls"], 1)
        self.assertEqual(verify(self.root/"timeout")[1], r)

    def test_sensitive_values_and_exception_never_leave_callback(self):
        secret = "fixture-personal-field"
        def invoke(job, left):
            if job["op"] == "query":
                return {"total": 100, "secret": secret}
            raise RuntimeError(secret)
        r = self.check("redact", [Target("a", "t", invoke)], replay=["quote.0"])
        self.assertEqual(r["verdict"], "INCOMPLETE")
        for path in (self.root/"redact").rglob("*"):
            if path.is_file():
                self.assertNotIn(secret.encode(), path.read_bytes())

    def test_graceful_pause_resumes_without_repeating_prefix(self):
        calls = []
        t = target("stable")
        def invoke(job, left):
            calls.append(job["op"])
            return t.call(job, left)
        targets = [Target(t.build, t.version, invoke)]
        r = self.check("pause", targets, budget=8, independent_count=0, stop_after=4)
        self.assertEqual(r["verdict"], "PAUSED")
        self.assertEqual(len(calls), 3)
        with self.assertRaises(ValueError):
            self.check("pause", targets, resume=True, budget=8, seed=1, independent_count=0)
        with self.assertRaises(ValueError):
            verify(self.root/"pause")
        for _ in range(2):
            r = self.check("pause", targets, resume=True, budget=8, independent_count=0)
            self.assertEqual(r["verdict"], "PASS")
            self.assertEqual(len(calls), 8)
        self.assertEqual(verify(self.root/"pause")[1], r)

    def test_interrupted_write_is_not_retried(self):
        def interrupt(job, left):
            if job["op"] == "action":
                raise KeyboardInterrupt()
            return dict(orders=0, stock=10)
        t = Target("stable", "shop-1", interrupt)
        with self.assertRaises(KeyboardInterrupt):
            self.check("crash", [t])
        with self.assertRaises(ValueError):
            self.check("crash", [target("stable")], resume=True)
        with self.assertRaises(ValueError):
            verify(self.root/"crash")

    def test_corruption_fails_closed(self):
        for artifact in ("final/report.html", "final/ci.md", "plan.json", "final/replay.json",
                         "final/plans-1.json", "observations.sqlite"):
            with self.subTest(artifact=artifact):
                root = self.root/"tamper"
                if not root.exists():
                    self.check("tamper", stage("clean"), replay=["order.3"])
                path = root/artifact
                data = path.read_bytes()
                path.write_bytes(b"bad")
                with self.assertRaises(ValueError):
                    verify(root)
                path.write_bytes(data)

    def test_receive_requires_all_and_cross_file_idempotence(self):
        result = self.check("ingest", stage("clean"), budget=35)
        plan = read(self.root/"ingest/plan.json")
        context, rows = events(plan, result, plan["targets"][0])
        ledger = self.root/"plan.sqlite"
        with self.assertRaises(ValueError):
            receive(ledger, rows[1:], context, rows)
        self.assertFalse(ledger.exists())
        self.assertEqual(receive(ledger, rows, context, rows)["added"], len(rows))
        self.assertEqual(receive(ledger, rows[::-1], context, rows)["added"], 0)
        altered = [dict(row, budget=99) for row in rows]
        with self.assertRaises(ValueError):
            receive(ledger, altered, context, altered)
        self.assertEqual(receive(ledger, rows, context, rows)["added"], 0)
        db = sqlite3.connect(ledger)
        with db:
            db.execute("DELETE FROM receipt WHERE seq=1")
        db.close()
        with self.assertRaises(ValueError):
            receive(ledger, rows, context, rows)

    def test_recorded_response_gap_and_version(self):
        data = recording("stable")
        data["rows"]["quote.0"].pop()
        r = self.check("offline", [from_recording(self.s, data)], replay=["quote.0"])
        self.assertEqual(r["counts"]["unknown"], 1)
        with self.assertRaises(ValueError):
            from_recording(dict(self.s, tenant="elsewhere"), data)

    def test_explicit_pairwise_and_cost(self):
        self.s["pairwise"] = True
        self.s["flows"][0]["exclude"] = [1, 2, 3, 4, 5, 9, 13]
        self.o["spec_id"] = digest(self.s)
        plan = make_plan(self.s, self.o, stage("clean"), budget=800, independent_count=0)
        report = preview(plan)
        cases = validate(self.s)
        self.assertTrue(report["fits"])
        self.assertNotIn("order.1", cases)
        for info in coverage(self.s, cases, report["mandatory"]).values():
            self.assertEqual(info["pairs"], info["possible_pairs"])
        r = self.check("cover", stage("clean"), budget=report["mandatory_calls"], independent_count=0)
        self.assertTrue(r["mandatory_ok"])
        self.assertEqual(r["costs"]["calls"], report["mandatory_calls"])

    def test_reject_unsupported_fields_and_changed_oracle(self):
        for spec in (dict(self.s, command="invalid"), dict(self.s, tenant="other"),
                     dict(self.s, axes=["a", "a"]), dict(self.s, mandatory=["missing"])):
            with self.assertRaises(ValueError):
                make_plan(spec, self.o, stage("broken"))
        with self.assertRaises(ValueError):
            make_plan(self.s, self.o, [target("stable")]*2)
        with self.assertRaises(ValueError):
            make_plan(self.s, self.o, stage("broken"), budget=True)

    def test_bool_not_number(self):
        self.o["rules"][0]["expected"] = True
        r = self.check("bool", [target("stable")], replay=["quote.0"])
        self.assertEqual(r["counts"]["violation"], 1)

    def test_all_strategies_respect_exclusions_and_cover(self):
        spec = deepcopy(self.s)
        spec["flows"][1]["exclude"] = [2, 5, 8]
        cases = validate(spec)
        for policy in POLICIES:
            visited = []
            def observe(case, reason):
                visited.append(case.id)
                return "ok", (), str(case.mask % 3)
            search(spec, cases, policy, 3, {"order.0": ("ok", (), "sentinel")}, observe)
            self.assertEqual(len(visited), len(cases)-1)
            self.assertEqual(set(visited), set(cases)-{"order.0"})

    def test_selector_never_reads_answers(self):
        def trace(name):
            r = self.check(name, stage("clean"), budget=96)
            return [(c["id"], c["reason"]) for c in r["cases"]]
        a = trace("old")
        self.o["rules"][0]["expected"] = 55
        self.assertEqual(trace("new"), a)
