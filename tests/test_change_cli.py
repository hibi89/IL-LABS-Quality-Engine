from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch

from examples.change_http import server
from quality_engine.__main__ import main
from quality_engine.change_adapter import Target, loopback
from quality_engine.change_demo import shop, target
from quality_engine.change_plan import make_plan, preview
from quality_engine.change_registry import receive
from quality_engine.change_report import events
from quality_engine.change_run import run
from quality_engine.contracts import read


class Command(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.spec, self.rules = shop()

    def cli(self, code, *args):
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            actual = main(["v3", *map(str, args)])
        self.assertEqual(code, actual, output.getvalue())
        return output.getvalue()

    def test_synthetic_loop(self):
        broken, repair, again = (self.root/n for n in ("a","b","c"))
        bank = self.root/"bank.sqlite"
        self.cli(1, "demo", "--out", broken)
        self.cli(2, "demo", "--out", broken)
        self.cli(0, "verify", broken)
        self.assertEqual(self.cli(1, "summary", broken),
                         (broken/"final/ci.md").read_text(encoding="utf8"))
        self.cli(0, "replay", broken/"final/replay.json", "--shop", "repair", "--out", repair)
        self.cli(0, "approve", repair, "--bank", bank, "--case", "order.3",
                 "--reviewer", "reviewer", "--ticket", "ticket")
        self.cli(1, "demo", "--stage", "again", "--bank", bank, "--out", again)
        self.assertIn("recurrence", read(again/"final/report.json")["counts"])
        missing = self.cli(2, "replay", again/"final/replay.json", "--shop", "repair",
                           "--out", self.root/"dropped")
        self.assertIn("--bank", missing)
        self.assertFalse((self.root/"dropped").exists())
        self.cli(0, "replay", again/"final/replay.json", "--shop", "repair",
                 "--out", self.root/"repeat", "--bank", bank)
        self.cli(0, "history", broken, repair, again, "--out", self.root/"checkpoint")
        history = read(self.root/"checkpoint/history.json")
        self.assertEqual(history["cases"]["order.3"], ["regression","fixed","recurrence"])
        self.cli(2, "history", broken, broken, "--out", self.root/"duplicate")
        self.cli(3, "history", broken, again, "--out", self.root/"disconnected")
        for index in (0, 1):
            self.cli(0, "receive", again, again/f"final/plans-{index}.json",
                     "--target", index, "--ledger", self.root/"in.sqlite")
        self.cli(3, "demo", "--budget", 5, "--out", self.root/"short")
        self.cli(3, "demo", "--without-oracle", "--out", self.root/"no-label")

    def test_init_plan_recording_and_ci_summary(self):
        p = self.root/"inputs"
        self.cli(0, "init", "--out", p)
        inputs = [p/"project.json", "--oracle", p/"oracle.json",
                  "--recording", p/"stable.json", "--recording", p/"duplicate.json"]
        signed = json.loads(self.cli(0, "plan", *inputs, "--shrink", 32))["scope_id"]
        repeated = json.loads(self.cli(0, "plan", *inputs, "--shrink", 32))["scope_id"]
        self.assertEqual(signed, repeated)
        changed = self.cli(2, "run", *inputs, "--out", self.root/"changed",
                           "--shrink", 32, "--seed", 1, "--expect-scope", signed)
        self.assertIn("scope_id", changed)
        self.assertFalse((self.root/"changed").exists())
        self.cli(3, "plan", *inputs, "--budget", 3)
        for flag in ("--recording",):
            self.cli(2, "run", *inputs, flag, p/"patched.json", "--out", self.root/"invalid")
        self.cli(1, "run", *inputs, "--out", self.root/"result", "--shrink", 32,
                 "--expect-scope", signed)
        self.assertEqual(read(self.root/"result/final/report.json")["scope_id"], signed)
        md = (self.root/"result/final/ci.md").read_text(encoding="utf8")
        for private in ("test-shop", "duplicate", "order.", "lab", "STOCK-01", "PRICE-01"):
            self.assertNotIn(private, md)
        self.assertIn("HOLD", md)
        self.cli(0, "verify", self.root/"result")

    def test_query_example_and_followup_scope(self):
        p = self.root/"switches"
        self.cli(0, "init", "--sample", "switches", "--out", p)
        options = [p/"project.json", "--oracle", p/"oracle.json",
                   "--recording", p/"candidate.json", "--budget", 32, "--seed", 92000]
        first, second = self.root/"first", self.root/"second"
        self.cli(0, "run", *options, "--out", first)
        summary = json.loads(self.cli(0, "plan", *options, "--extend", first))
        self.assertEqual(summary["previously_seen"], 16)
        self.cli(1, "run", *options, "--extend", first, "--expect-scope", summary["scope_id"],
                 "--out", second)
        result = read(second/"final/report.json")
        self.assertEqual(result["progress"]["visited"], 31)
        self.assertEqual([c["id"] for c in result["cases"] if c["failed"]], ["probe.154"])
        self.cli(0, "history", first, second, "--out", self.root/"history")
        self.cli(2, "run", *options, "--extend", second, "--out", self.root/"invalid")

    def test_loopback_trials_cost_scope_and_resume(self):
        with server("duplicate") as host:
            thread = Thread(target=host.serve_forever, daemon=True)
            thread.start()
            try:
                port = host.server_port
                p = self.root/"inputs"
                self.cli(0, "init", "--out", p)
                opts = [p/"project.json", "--oracle", p/"oracle.json",
                        "--endpoint", port, "duplicate", "shop-1", "--independent", 0]
                self.cli(2, "plan", *opts)
                opts.append("--allow-test-actions")
                with patch("http.client.HTTPConnection.request", side_effect=AssertionError):
                    scope = json.loads(self.cli(0, "plan", *opts))["scope_id"]
                    other = list(opts)
                    other[other.index(port)] = 1024 if port > 1024 else 1025
                    self.cli(2, "run", *other, "--expect-scope", scope,
                             "--out", self.root/"wrong-port")
                    self.assertFalse((self.root/"wrong-port").exists())
                self.cli(3, "run", *opts, "--out", self.root/"paused", "--stop-after", 4)
                self.cli(2, "run", *other, "--out", self.root/"paused", "--resume")
                self.cli(1, "run", *opts, "--out", self.root/"paused", "--resume")
                self.cli(0, "verify", self.root/"paused")
                rows = read(self.root/"paused/final/report.json")["cases"]
                self.assertEqual(rows[0]["calls"], 8)  # two capability checks, resets, submits, reads
                self.assertEqual(rows[1]["calls"], 4)
                wrong = loopback(port, "other", "shop-1", self.spec, allow_actions=True)
                r = run(self.spec, self.rules, [wrong], self.root/"wrong", replay=["order.3"])
                self.assertEqual(r["verdict"], "INCOMPLETE")
                self.assertTrue(all(c["calls"] == 2 for c in r["cases"]))
            finally:
                host.shutdown()
                thread.join(5)

    def test_unknown_baseline_cannot_hide_a_confirmed_failure(self):
        def missing(job, limit):
            if job["op"] == "read":
                return {}
            return target("stable").call(job, limit) if job["op"] != "action" else {}
        r = run(self.spec, self.rules, [Target("prior","1",missing), target("duplicate")],
                self.root/"partial", replay=["order.3"])
        self.assertEqual(r["verdict"], "HOLD")
        self.assertEqual(r["cases"][-1]["state"], "violation")
        self.assertEqual(r["cases"][-1]["stability"], ["unknown", "stable"])

    def test_missing_part_of_oracle_visible_before_calls(self):
        self.rules["rules"].pop(1)
        p = make_plan(self.spec, self.rules, [target("stable")])
        gap = preview(p)["no_oracle"]
        self.assertEqual(gap["order.0"], ["stock"])
        self.assertNotIn("quote.0", gap)

    def test_same_run_cannot_switch_tenants_across_files(self):
        r = run(self.spec, self.rules, [target("stable")], self.root/"a", budget=10)
        plan = read(self.root/"a/plan.json")
        ctx, batch = events(plan, r, plan["targets"][0])
        path = self.root/"plans.db"
        receive(path, batch, ctx, batch)
        foreign = [dict(item, event_id="x"+str(n), tenant_alias="elsewhere")
                   for n, item in enumerate(batch)]
        with self.assertRaises(ValueError):
            receive(path, foreign, dict(ctx, tenant_alias="elsewhere"), foreign)
