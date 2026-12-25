import unittest

from quality_engine.contracts import read
from quality_engine.coverage_design import design
from quality_engine.coverage_replay import execute
from quality_engine.evaluate import evaluate
from quality_engine.plan import build
from .test_coverage_design import SAMPLE


class Replay(unittest.TestCase):
    def setUp(self):
        self.q = read(SAMPLE)
        self.p = design(self.q)

    def run_case(self, callback, oracle=lambda x:0, **kwargs):
        return execute(self.q,self.p,"r1",callback,oracle,oracle_version="o1",**kwargs)

    def test_missing(self):
        self.assertEqual(self.run_case(lambda x:1,None)["findings"]["verdict"],"INCONCLUSIVE")
        r = self.run_case(lambda x:0,skip=[0])
        self.assertEqual(r["findings"]["verdict"],"HOLD")
        self.assertEqual(r["costs"]["calls"],7)
        self.assertLess(r["coverage"]["executed"]["patterns"]["4"]["count"],538)
        self.assertNotIn("expect",str(r["jobs"]))

    def test_changed(self):
        r = self.run_case(lambda x:0)
        s = self.run_case(lambda x:0,lambda x:1)
        self.assertNotEqual(r["jobs"]["plan_id"],s["jobs"]["plan_id"])
        check = dict(id=s["jobs"]["jobs"][0]["id"].split("/")[0].removeprefix("check."),part="functional",
                     cases=[dict(input=j["input"],expect=1) for j in s["jobs"]["jobs"]])
        fixed = build(dict(schema=1,project=self.q["id"],checks=[check]))
        self.assertEqual(fixed.fingerprint,s["jobs"]["plan_id"])
        with self.assertRaises(ValueError):
            evaluate(fixed,r["observations"],"r1")

    def test_unstable(self):
        it = iter([1]+[0]*9)
        r = self.run_case(lambda x:next(it))
        self.assertEqual(r["findings"]["results"][0]["status"],"UNSTABLE")
        self.assertEqual(r["costs"]["calls"],10)

    def test_shrink(self):
        self.q["confirmation_budget"] = 12
        self.p = design(self.q)
        r = self.run_case(lambda x:x["C"])
        result = r["findings"]["results"][0]
        self.assertEqual(result["best"],[0,0,1,0,0,0,0,0])
        self.assertEqual(result["minimum"],"single-axis")
        self.assertLessEqual(r["costs"]["calls"],20)
        costs = self.run_case(lambda x:1/0)["costs"]
        self.assertEqual(costs["errors"],costs["calls"])
        self.assertLessEqual(costs["calls"],20)

    def test_block(self):
        self.p["rows"].reverse()
        calls = []
        with self.assertRaises(ValueError):
            self.run_case(calls.append)
        self.assertFalse(calls)

    def test_keep_different_rules_separate(self):
        self.q["confirmation_budget"] = 8
        self.p = design(self.q)
        r = self.run_case(lambda x: 1 if x["A"] else 2,
                          failure_kind=lambda x,item: "rule"+str(item["value"]))
        self.assertEqual(r["findings"]["results"][0]["best"], [1]+[0]*7)
        self.assertEqual(r["costs"]["retries"], r["costs"]["confirmation"])
        r = self.run_case(lambda x: 1, repeat=False)
        self.assertEqual(r["costs"]["calls"],8)
        self.assertEqual(r["findings"]["results"][0]["status"],"CANDIDATE")
