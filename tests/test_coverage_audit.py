import unittest
from quality_engine.coverage_audit import check_rows, projections, restore, reference


class TableTest(unittest.TestCase):
    def test_scores(self):
        for name, score in zip("GRM", [(112,364,539,448,7), (112,356,537,448,6), (112,368,538,446,5)]):
            req = dict(variables=list("ABCDEFGH"), baseline=[0]*8, profile=name,
                       hypothesis=dict.fromkeys("ABCD", 0), required_rows=[])
            stats = projections(req, restore(req), reference(req["variables"]))["patterns"]
            self.assertEqual((*[v["count"] for v in stats.values()], stats["4"]["minimum"]), score)
            self.assertEqual(len(stats["4"]["gained"])-len(stats["4"]["lost"]), score[2]-507)

    def test_distinct_errors(self):
        gold = [[0], [1]]
        for rows, issue in [([[0],[0]], "duplicate"), (gold[::-1], "order"),
                            (gold[:1], "membership"), ([[False],[1]], "membership")]:
            self.assertIn(issue, check_rows(rows, gold)["issues"])
