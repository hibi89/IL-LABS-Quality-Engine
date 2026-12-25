import unittest
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from quality_engine.__main__ import main
from quality_engine.contracts import read, pretty, digest
from quality_engine.coverage_design import design, transform, summarize
from quality_engine.coverage_audit import audit, restore, reference

SAMPLE = Path(__file__).resolve().parents[1]/"examples"/"coverage_flags.json"


class Flags(unittest.TestCase):
    def test_all(self):
        q = read(SAMPLE)
        for axes, bits, m in product(combinations(q["variables"],4), product(range(2),repeat=4), "GRM"):
            q.update(hypothesis=dict(zip(axes,bits)), profile=m)
            order, rows = transform(q)
            self.assertEqual(rows, restore(q))
            self.assertEqual(len(set(map(tuple,rows))), 8)
            self.assertEqual(sum(len(set(zip(*p))) for p in combinations(zip(*rows),2)), 112)
            delta = {tuple(r[q["variables"].index(n)] ^ v for n,v in zip(axes,bits)) for r in rows}
            self.assertEqual(sum(sum(d) <= 1 for d in delta), 5)

    def test_cli(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            p, q = root/"plan.json", root/"q.json"
            req = read(SAMPLE)
            self.assertEqual(main(["design",str(SAMPLE),"--out",folder]), 2)
            self.assertFalse(p.exists())
            self.assertEqual(main(["design",str(SAMPLE),"--out",folder+"/ok"]),0)
            submitted = read(root/"ok"/"plan.json")
            self.assertEqual(["".join(map(str,r)) for r in submitted["rows"]],
                             "10110000 00111100 11111011 10010111 10101101 10001010 01100110 01000001".split())
            self.assertTrue(audit(req,submitted)["verified"])
            submitted["rows"][0][0] ^= 1
            submitted["row_ids"] = list(map(digest, submitted["rows"]))
            submitted["coverage"] = summarize(req,submitted["rows"],reference(req["variables"]))
            del submitted["design_id"]
            submitted["design_id"] = digest(submitted)
            p.write_text(pretty(submitted))
            self.assertEqual(main(["audit-design",str(SAMPLE),str(p),"--out",folder+"/bad"]),1)
            self.assertEqual(read(root/"bad"/"audit.json")["positions"],[1])
            q.write_text(pretty(dict(req,search_budget=7)))
            self.assertEqual(main(["design",str(q),"--out",folder+"/hold"]),3)
            self.assertEqual(read(root/"hold"/"plan.json")["rows"],[])
            q.write_text('{"schema":1,"schema":2}')
            self.assertEqual(main(["design",str(q),"--out",folder+"/dup"]),2)

    def test_boundary(self):
        req = read(SAMPLE)
        for changes in [dict(extra=1),dict(seed=True),dict(confirmation_budget=4097),
                        dict(baseline=[False]*8),dict(source=""),dict(variables=["A"]*8)]:
            with self.assertRaises(ValueError):
                design(dict(req,**changes))
        for changes in [dict(hypothesis={},source="none"),dict(hypothesis={"B":1})]:
            plan = design(dict(req,**changes))
            self.assertEqual(plan["status"],"FALLBACK")
            self.assertEqual(plan["rows"],reference(req["variables"]))
