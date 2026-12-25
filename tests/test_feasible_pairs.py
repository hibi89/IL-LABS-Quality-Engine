from itertools import product
import unittest

from quality_engine.contracts import read
from quality_engine.coverage_design import design
from quality_engine.coverage_audit import audit
from quality_engine.feasible_pairs import replan, model, pairs
from quality_engine.witness import solve
from .test_coverage_design import SAMPLE


class Feasible(unittest.TestCase):
    def setUp(self):
        self.q = dict(read(SAMPLE), search_budget=16, required_rows=[[0]*8],
                      rules=[dict(id="signed",terms={"A":1,"B":-1},min=0,max=0)])

    def test_census(self):
        p = design(self.q)
        self.assertTrue(audit(self.q,p)["verified"])
        self.assertEqual(p["rows"][0],[0]*8)
        truth = set().union(*(pairs(row) for row in product(range(2),repeat=8) if row[0]==row[1]))
        self.assertEqual(set(p["feasibility"]["possible"]),truth)
        self.assertEqual(len(truth),110)
        self.assertEqual(p["feasibility"]["impossible"],["01:01","01:10"])
        self.assertTrue(all(r[0]==r[1] for r in p["rows"]))

    def test_budget(self):
        rows, reason, info = replan(self.q,1)
        self.assertEqual((rows,reason,info["pins"],len(info["unknown"])),([], "UNKNOWN",["unknown"],112))
        r = solve(model(self.q),9)
        self.assertEqual((r["status"],len(r["witnesses"])),("UNKNOWN",1))
        self.assertEqual(design(dict(self.q,search_budget=2))["status"],"HOLD")

    def test_conflict(self):
        p = design(dict(self.q,required_rows=[[1]+[0]*7]))
        self.assertEqual((p["status"],p["reason"]),("HOLD","pin infeasible"))
        self.q["rules"].append(dict(id="different",terms={"A":1,"B":-1},min=1,max=1))
        self.q["required_rows"] = []
        p = design(self.q)
        self.assertEqual(p["reason"],"INFEASIBLE")
        self.assertTrue(audit(self.q,p)["verified"])

    def test_six_row_rescue(self):
        for pin in ([0]*8,[1]*8,[1,0]*4):
            for rules in ([],[dict(id="relative",terms={"A":1,"B":1 if pin[0]!=pin[1] else -1},
                                   min=pin[0]^pin[1],max=pin[0]^pin[1])]):
                q = dict(self.q,search_budget=6,required_rows=[pin],rules=rules)
                p = design(q)
                self.assertTrue(audit(q,p)["verified"])
                self.assertEqual(p["status"],"READY")
                self.assertEqual(p["rows"][0],pin)
                self.assertEqual(len(p["rows"]),6)
                self.assertEqual(p["coverage"]["patterns"]["2"]["count"],110 if rules else 112)
                self.assertLessEqual(p["nodes"],200000)
        q = dict(self.q,search_budget=5,rules=[])
        self.assertEqual(design(q)["status"],"HOLD")
        rows,reason,info = replan(dict(q,search_budget=6),budget=5601)
        self.assertEqual((rows,reason),([],"UNKNOWN"))
        self.assertLessEqual(info["nodes"],5601)
