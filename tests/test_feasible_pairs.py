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
