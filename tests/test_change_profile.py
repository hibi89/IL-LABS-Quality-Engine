"""The handoff carries synthetic test plans only. No reader or model is executed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.plan_profile import create, score
from quality_engine.contracts import read


class PlanProfile(TestCase):
    def test_projections_and_atomic_rejection(self):
        with TemporaryDirectory() as tmp:
            kit = Path(tmp) / "fixture"
            expected = create(kit)
            index = read(kit / "index.json")
            self.assertEqual(expected, read(kit / "expected.json"))
            self.assertEqual(index["suite_id"], expected["suite_id"])
            self.assertEqual(len(index["steps"]), 24)
            self.assertEqual(len(list(kit.iterdir())), 26)
            answers = {r["id"]: r for r in expected["results"]}
            self.assertEqual(len(answers), 24)
            self.assertEqual({k for k, r in answers.items() if r["added"] == 4},
                             {"valid", "next-build"})
            self.assertEqual({k for k, r in answers.items() if r["repeated"] == 4},
                             {"same-event", "reordered", "resend"})
            self.assertEqual(sum(r["disposition"] == "quarantine" for r in answers.values()), 19)
            self.assertEqual([s["id"] for s in index["steps"]], list(answers))
            for item in index["steps"]:
                self.assertEqual(item["file"], item["id"] + ".json")
                for row in read(kit / item["file"]):
                    self.assertEqual(row["source_kind"], "synthetic")
                    self.assertFalse({"actual", "expected", "inputs", "oracle", "token"} & row.keys())
            rows = read(kit / "valid.json")
            self.assertEqual(rows, index["trusted"]["base"]["records"])
            self.assertEqual(len(rows), 4)
            self.assertEqual([r["case_id"] for r in rows if r["mandatory"]], ["quote.0"])
            self.assertEqual(sum(r["selection_reason"] == "independent" for r in rows), 1)
            self.assertTrue(all(r["prediction_ref"] is None and r["budget"] == 2 for r in rows))
            self.assertEqual(len(read(kit / "missing-control.json")), 3)
            self.assertEqual(len(read(kit / "late-conflict.json")), 5)
            with self.assertRaises(ValueError):
                create(kit)
            self.assertEqual(read(kit / "expected.json"), expected)

    def test_response_scope_types_and_mismatches(self):
        with TemporaryDirectory() as tmp:
            answer = create(Path(tmp) / "sample")
            self.assertEqual(score(answer, answer), [])
            rows = answer["results"]
            def patch(**changes):
                return dict(answer, results=[dict(rows[0], **changes), *rows[1:]])
            self.assertEqual(score(answer, patch(added=1)), ["late-conflict"])
            for value in (dict(answer, suite_id="old"), dict(answer, results=rows[1:]),
                          patch(id="wrong"), patch(added=False), patch(repeated=-1),
                          patch(disposition="pass"), patch(path="anything")):
                with self.subTest(response=value["results"][0]), self.assertRaises(ValueError):
                    score(answer, value)
