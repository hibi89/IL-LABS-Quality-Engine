import random
import unittest
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.witness_study import replay
from quality_engine.__main__ import main
from quality_engine.contracts import read
from quality_engine.witness import probe_rows, replay_spec, solve


def fixture(name):
    return read(Path(__file__).resolve().parents[1] / "examples" / f"witness_{name}.json")


def census(model):
    names = model["variables"]
    valid = set()
    for bits in product((0, 1), repeat=len(names)):
        row = dict(zip(names, bits))
        for rule in model["rules"]:
            total = sum(rule["terms"].get(k, 0) for k in names if row[k])
            if total < rule["min"] or total > rule["max"]:
                break
        else:
            valid.add(bits)
    return valid


class WitnessTests(unittest.TestCase):
    def test_census(self):
        rng = random.Random(251225)
        names = list("abcdefgh")
        seen = set()
        for _ in range(300):
            rules = []
            for j in range(rng.randrange(1, 8)):
                terms = {k: rng.choice([-5, -3, -1, 1, 2, 4])
                         for k in rng.sample(names, rng.randint(1, 8))}
                m = rng.randint(-6, 6)
                rules.append(dict(id=str(j), terms=terms, min=m, max=m+rng.randrange(9)))
            model = dict(schema="witness/1", id="random", variables=names, rules=rules)
            answers = census(model)
            r = solve(model)
            seen.add(r["status"])
            self.assertEqual(r["status"], ["INFEASIBLE", "UNIQUE", "MULTIPLE"][min(len(answers), 2)])
            points = {tuple(p[k] for k in names) for p in r["witnesses"]}
            self.assertTrue(points <= answers)
            self.assertEqual(len(points), min(len(answers), 2))
            if not answers:
                core = [x for x in rules if x["id"] in r["conflict"]]
                self.assertFalse(census(dict(model, rules=core)))
                self.assertTrue(r["inclusion_minimal"])
                for rule in core:
                    self.assertTrue(census(dict(model, rules=[x for x in core if x != rule])))
        self.assertEqual(len(seen), 3)

    def test_conflict(self):
        model = fixture("policy")
        r = solve(model)
        self.assertNotIn("irrelevant", r["conflict"])
        self.assertEqual(len(r["conflict"]), 5)
        short = solve(model, r["search_nodes"])
        self.assertFalse(short["inclusion_minimal"])
        self.assertEqual(short["status"], "INFEASIBLE")
        self.assertEqual(short["core_nodes"], 0)

    def test_ambiguity(self):
        model = fixture("orders")
        self.assertEqual(solve(model)["different"], list("ABCD"))
        model["rules"].append(dict(id="order", terms={"C": 1, "D": 1}, min=0, max=0))
        self.assertEqual(solve(model)["status"], "UNIQUE")
        self.assertEqual(solve(model)["witnesses"], [dict(A=1, B=1, C=0, D=0)])

    def test_budget(self):
        model = dict(schema="witness/1", id="x", variables=["a"], rules=[])
        self.assertEqual(solve(model, 1)["status"], "UNKNOWN")
        self.assertEqual(solve(model, 2)["witnesses"], [{"a": 0}])
        self.assertEqual(solve(model, 2)["status"], "UNKNOWN")
        self.assertEqual(solve(model, 3)["status"], "MULTIPLE")
        model["variables"] = [str(i) for i in range(256)]
        self.assertEqual(solve(model, 258)["status"], "MULTIPLE")

    def test_invalid(self):
        m = fixture("orders")
        for bad in [dict(m, extra=1), dict(m, variables=["A", "A"]),
                    dict(m, rules=m["rules"]*2), dict(m, variables=["A"])]:
            with self.assertRaises(ValueError):
                solve(bad)
        for value in [False, 1.5, 0, 10**16]:
            m["rules"][0]["terms"]["A"] = value
            with self.assertRaises(ValueError):
                solve(m)

    def test_replay(self):
        before, after = replay()["history"]
        self.assertEqual(before["counts"]["FAIL"], 1)
        self.assertEqual(after["counts"]["PASS"], 2)
        m = fixture("orders")
        r = solve(m)
        r["witnesses"][0]["A"] = True
        with self.assertRaises(ValueError):
            replay_spec(m, r, bool)
        with self.assertRaises(ValueError):
            replay_spec(m, solve(m, 1), bool)

    def test_cli(self):
        with TemporaryDirectory() as d:
            args = ["witness", str(Path(__file__).resolve().parents[1] / "examples/witness_orders.json"),
                    "--out", d + "/run", "--nodes", "1"]
            self.assertEqual(main(args), 3)
            self.assertEqual(main(args), 2)
            self.assertEqual(read(d + "/run/witness.json")["status"], "UNKNOWN")

    def test_probes(self):
        rows = [dict(zip("abc", bits)) for bits in product((0, 1), repeat=3)][:4]
        original = deepcopy(rows)
        plan = probe_rows(rows, dict(a=1, b=1, c=1))
        self.assertEqual(sorted(sum(x.values()) for x in plan), [2, 2, 2, 3])
        self.assertEqual(rows, original)
        for hints in [{"q": 1}, {"a": True}, {}, {"a": 3}]:
            with self.assertRaises(ValueError):
                probe_rows(rows, hints)
        with self.assertRaises(ValueError):
            probe_rows(rows[:2], dict(a=0, b=1))

    def test_extended(self):
        from itertools import combinations
        from quality_engine.witness import probe_plan
        model = read(Path(__file__).resolve().parents[1] / "examples/probe_flags.json")
        r = probe_plan(model)
        n = len(r["baseline"])
        self.assertEqual(r["pair_complete"][:n], r["fixed_budget"])
        for k, j in combinations(model["variables"], 2):
            self.assertEqual(len({(p[k], p[j]) for p in r["pair_complete"]}), 4)
        self.assertLess(r["pairs_covered"], r["pairs_total"])
        with self.assertRaises(ValueError):
            probe_plan(dict(model, variables=["a", "a"]))

    def test_studies(self):
        from examples.probe_study import study as probes
        from examples.witness_study import study
        r = study()
        self.assertEqual(r["detected"], dict(pairwise=507, target=1120, wrong=0))
        stats = probes()
        self.assertEqual(stats["d1"]["neighbors"], 4480)
        self.assertLess(stats["d2"]["neighbors"], stats["d2"]["pairwise"])
