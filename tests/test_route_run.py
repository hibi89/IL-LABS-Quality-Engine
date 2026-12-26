from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import sys

from examples.route_demo import fixture, target
from quality_engine.change_adapter import Target
from quality_engine.change_registry import approve
from quality_engine.contracts import read
from quality_engine.routes import plan, preflight, run, verify
from quality_engine.routes.__main__ import main
from quality_engine.routes.sensor import Paths


class RouteEvidence(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.request, self.spec, self.rules = fixture()
        self.offer = plan(self.request)
        self.inputs = self.request, self.offer, self.spec, self.rules

    def exercise(self, name, targets, bank=None):
        path = self.root/name
        options = dict(calls=64, bank=bank)
        review = preflight(*self.inputs, targets, **options)
        report = run(*self.inputs, targets, path, expect_scope=review["scope"], **options)
        self.assertEqual(verify(path, expect_scope=review["scope"]), report)
        self.assertEqual(report["calls"], review["calls"])
        self.assertEqual(len(review["independent"]), 1)
        return report

    def test_stable_drift_vs_missing_vs_business_failure(self):
        for build, why in (("swapped", "business_failures"), ("duplicate", "business_failures"),
                           ("drift", "drift"), ("missing", "unknown")):
            r = self.exercise(build, [target("clean"), target(build)])
            self.assertEqual(r["verdict"], "INCOMPLETE" if build == "missing" else "HOLD")
            self.assertIn(3, r["coverage"][why])
            self.assertEqual(r["release"], "NOT_AUTHORIZED")
            if build == "drift":
                self.assertEqual(r["coverage"]["missing_routes"], [2])
                self.assertFalse(r["coverage"]["business_failures"])
                self.assertEqual(r["coverage"]["supplement"]["state"], "NO_UNSEEN_COVER")

    def test_bad_scope_budget_or_oracle_no_calls(self):
        calls = []
        targets = [Target("before", "v1", lambda *x: calls.append(1))]
        token = preflight(*self.inputs, targets, calls=64)["scope"]
        path = self.root/"refuse"
        for budget in (1, 63):
            bad = preflight(*self.inputs, targets, calls=budget)
            with self.assertRaises(ValueError):
                run(*self.inputs, targets, path, calls=budget,
                    expect_scope=bad["scope"] if budget == 1 else token)
        self.rules["rules"][0]["expected"][0] = False
        with self.assertRaises(ValueError):
            run(*self.inputs, targets, path, calls=64, expect_scope=token)
        self.assertEqual(calls, [])
        self.assertFalse(path.exists())

    def test_reviews_preserved_and_unverified_edits_rejected(self):
        bank = self.root/"bank.sqlite"
        r = self.exercise("fix", [target("duplicate"), target("repaired")])
        self.assertEqual(r["verdict"], "PASS")
        approve(self.root/"fix"/"run", bank, "dispatch.3", "simulation", "ticket")
        targets = [target("repaired"), target("duplicate")]
        r = self.exercise("return", targets, bank)
        rows = read(self.root/"return"/"run"/"final"/"report.json")["cases"]
        self.assertIn("recurrence", [row["state"] for row in rows])
        with self.assertRaises(ValueError):
            run(*self.inputs, targets, self.root/"missing-bank", calls=64, expect_scope=r["scope"])
        with self.assertRaises(ValueError):
            verify(self.root/"return", expect_scope="wrong")
        (self.root/"return"/"result.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            verify(self.root/"return", expect_scope=r["scope"])

    def test_changed_v3_evidence_is_not_reused(self):
        r = self.exercise("first", [target("clean")])
        (self.root/"first"/"run"/"final"/"ci.md").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            verify(self.root/"first", expect_scope=r["scope"])
        with self.assertRaises(FileExistsError):
            run(*self.inputs, [target("clean")], self.root/"first", calls=64, expect_scope=r["scope"])

    def test_trace_requires_observation(self):
        p = Paths([["read"], ["read", "read"]])
        self.assertEqual(p.observe(["read", "read"], {"items": 1})["route"], 1)
        self.assertEqual(p.observe(["other"], {"items": 1})["route"], -1)
        for trace, values in (([], {"items": 1}), (["read"], {"route": 1}), (["read"], {})):
            with self.assertRaises(ValueError):
                p.observe(trace, values)
        with self.assertRaises(ValueError):
            Paths([["read"], ["read"]])

    def test_cli_and_redacted_summary(self):
        def cmd(rc, *args):
            out = StringIO()
            with patch.object(sys, "argv", ["routes", *map(str, args)]), redirect_stdout(out), redirect_stderr(StringIO()):
                self.assertEqual(main(), rc)
            return out.getvalue()
        folder = self.root/"data"
        cmd(0, "init", "--out", folder)
        req, offer = folder/"request.json", self.root/"offer.json"
        cmd(0, "plan", req, "--out", offer)
        cmd(2, "plan", req, "--out", offer)
        cmd(0, "audit", req, offer)
        args = (req, offer, "--project", folder/"project.json", "--oracle", folder/"oracle.json",
                "--candidate", folder/"duplicate.json")
        cmd(3, "preflight", *args, "--calls", 1)
        import json
        token = json.loads(cmd(0, "preflight", *args, "--calls", 64))["scope"]
        path = self.root/"run"
        cmd(1, "run", *args, "--calls", 64, "--out", path, "--expect-scope", token)
        cmd(0, "verify", path, "--expect-scope", token)
        text = cmd(1, "summary", path, "--expect-scope", token)
        self.assertIn("HOLD", text)
        for key in ("dispatch", "parcel", "duplicate", token):
            self.assertNotIn(key, text)
