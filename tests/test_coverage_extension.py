import unittest
from itertools import combinations, product

from quality_engine.contracts import read
from quality_engine.coverage_audit import audit, restore
from quality_engine.coverage_design import design, transform
from quality_engine.coverage_replay import execute
from .test_coverage_design import SAMPLE


class Extension(unittest.TestCase):
    def setUp(self):
        self.q = read(SAMPLE.with_name("coverage_robust.json"))

    def test_all_mappings(self):
        names = self.q["variables"]
        for axes,bits in product(combinations(names,4), product(range(2),repeat=4)):
            for size in (9,12,13,16,17):
                q = dict(self.q, hypothesis=dict(zip(axes,bits)), baseline=[1,0]*4, profile=f"R{size}")
                order, rows = transform(q)
                self.assertEqual(rows,restore(q))
                self.assertEqual(len(set(map(tuple,rows))),size)
                self.assertEqual(sum(len(set(zip(*cols))) for cols in combinations(zip(*rows),2)),112)
                seen = {tuple(r[names.index(n)] ^ b for n,b in zip(axes,bits)) for r in rows}
                self.assertTrue(all(p in seen for p in product(range(2),repeat=4)
                                    if sum(p) <= (1 if size==9 else 2) or size>=16))

    def test_extents(self):
        for size,c4,hits,low in [(9,573,40,1),(12,781,48,0),(13,792,52,1),
                                 (16,961,48,0),(17,970,52,1)]:
            q = dict(self.q,profile=f"R{size}", search_budget=100)
            p = design(q)
            self.assertTrue(audit(q,p)["verified"])
            self.assertEqual((len(p["rows"]),len(p["row_reasons"])),(size,size))
            self.assertEqual(p["coverage"]["patterns"]["4"]["count"],c4)
            self.assertEqual(p["coverage"]["swaps"]["covered"][1],hits)
            self.assertEqual(p["coverage"]["swaps"]["minimum"][1],low)
            p["coverage"]["swaps"]["covered"][1] += 1
            self.assertFalse(audit(q,p)["verified"])
            low_budget = dict(q,search_budget=size-1)
            held = design(low_budget)
            self.assertEqual(held["status"],"HOLD")
            self.assertTrue(audit(low_budget,held)["verified"])

    def test_lost_execution(self):
        plan = design(self.q)
        result = execute(self.q,plan,"v1",lambda x:0,lambda x:0,oracle_version="t",skip=[16])
        self.assertEqual(result["costs"]["calls"],16)
        self.assertEqual(result["coverage"]["valid"]["swaps"]["minimum"][1],0)
        self.assertEqual(result["findings"]["verdict"],"HOLD")

    def test_no_implicit_upgrade(self):
        regular = dict(self.q,schema="coverage-plan/1",profile="R")
        self.assertEqual(len(design(regular)["rows"]),8)
        for changes in [dict(schema="coverage-plan/1"), dict(hypothesis={},source="none"),
                        dict(profile="R"), dict(required_rows=[[0]*8])]:
            with self.assertRaises(ValueError):
                design(dict(self.q,**changes))
