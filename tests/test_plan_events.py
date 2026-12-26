from unittest import TestCase

from examples.build_history import assess, history
from quality_engine.contracts import decode_json, pretty
from quality_engine.plan_events import accept_batch, test_plan as make_plan


class OfflinePlans(TestCase):
    def setUp(self):
        self.scope = dict(run_id="run1", tenant_alias="lab", source_kind="synthetic",
                          input_version="i", policy_version="p", build_ref="b",
                          engine_version="e", plan_version="v", seed=0)
        self.row = make_plan(self.scope, event_id="e1", case_id="c1",
                             observed_at="2026-12-26T01:00:00Z", budget=6, reason="fixed")

    def test_roundtrip(self):
        rows = decode_json(pretty([self.row]*2).encode())
        self.assertEqual(accept_batch(rows, self.scope), [self.row])
        self.assertIsNone(self.row["prediction_ref"])

    def test_quarantine(self):
        for change in (dict(budget=7), dict(event_id="e2"), dict(tenant_alias="foreign"),
                       dict(input_version="new"), dict(policy_version="new"), dict(run_id="x"),
                       dict(build_ref="other"), dict(seed=1), dict(source_kind="observed"),
                       dict(plan_version="new"), dict(engine_version="other")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                other = dict(self.row, **change)
                if "event_id" not in change and "budget" not in change:
                    other.update(event_id="e2", case_id="c2")
                accept_batch([self.row, other], self.scope)
        with self.assertRaises(ValueError):
            accept_batch([], self.scope)

    def test_invalid_single_record(self):
        for change in (dict(schema_version=1), dict(kind="decision"), dict(token="raw"),
                       dict(observed_at="2026-01-01"), dict(budget=True), dict(mandatory=1),
                       dict(mandatory=False), dict(prediction_ref="expired"), dict(seed=False)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                accept_batch([dict(self.row, **change)], self.scope)

    def test_independent_probe(self):
        probe = dict(self.row, case_id="c2", event_id="e2", selection_reason="independent",
                     mandatory=False)
        self.assertEqual(len(accept_batch([self.row, probe], self.scope)), 2)

    def test_unknown_and_recurrence(self):
        good = [[[0, 255], [0, 30], [0, 225]], []]
        bad = [good[0], [0]]
        self.assertEqual(assess([good, bad], 3), "unknown")
        self.assertEqual(assess([bad], 3), "unknown")
        self.assertEqual(assess([bad, bad], 4), "unknown")
        self.assertEqual(assess([good, good], 3), "pass")
        self.assertEqual(assess([bad, bad], 3), "failure")
        self.assertEqual(list(history(["failure", "pass", "unknown", "failure"])),
                         ["failure", "fix_confirmed", "unknown", "recurrence"])
