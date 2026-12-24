from unittest import TestCase
from unicodedata import normalize

from quality_engine.contracts import Invalid
from quality_engine.evaluate import evaluate
from quality_engine.plan import build
from quality_engine.report import render


class Reasons(TestCase):
    def setUp(self):
        self.policy = {"allow": ["수량이 부족합니다.", "재고 부족"], "incompatible": ["배송 완료"]}
        self.spec = {"schema": 1, "project": "store", "checks": [
            {"id": "stock", "part": "orders", "cases": [
                {"input": {"count": 0}, "expect": "WAIT", "reasons": self.policy}]}]}
        self.plan = build(self.spec)

    def run_case(self, reason, decision="WAIT"):
        obs = {"id": self.plan.jobs[0]["id"], "value": {"reason": reason, "decision": decision}}
        ev = {"schema": 1, "source": "synthetic", "project": "store",
              "plan_id": self.plan.fingerprint, "runs": [{"revision": "a", "observations": [obs]}]}
        report = evaluate(self.plan, ev, "a")
        self.assertNotIn("배송 완료", render(report))
        return report["details"][0]["issues"]

    def test_allow(self):
        self.assertEqual(self.run_case(normalize("NFD", " 재고   부족 ")), [])
        self.assertEqual(self.run_case("수량이 부족합니다."), [])
        self.assertNotIn("재고 부족", str(self.plan.request()))

    def test_issues(self):
        self.assertEqual(self.run_case("배송 완료"), ["incompatible_reason"])
        self.assertEqual(self.run_case("재고 부족", "OK"), ["wrong_decision"])
        for value in ["재고 부족 아님", "수량이 충분합니다.", "재고 부족 100개"]:
            self.assertEqual(self.run_case(value), ["unverified_reason"])
        for value in [" ", 1, None, []]:
            self.assertEqual(self.run_case(value), ["invalid_reason"])

    def test_collision(self):
        self.policy["incompatible"] = [" 재고  부족 "]
        with self.assertRaises(Invalid):
            build(self.spec)

    def test_profile_changes_invalidate_prior_plan(self):
        self.policy["allow"].append("품절")
        self.assertNotEqual(self.plan.fingerprint, build(self.spec).fingerprint)
