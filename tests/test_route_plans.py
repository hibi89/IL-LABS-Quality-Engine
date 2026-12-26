from itertools import combinations
from random import Random
from unittest import TestCase

from examples.route_demo import fixture
from examples.route_study import fixture as contract, exhaustive
from quality_engine.routes import audit, greedy, plan
from quality_engine.routes.planner import supplement


def covers(request, probes):
    rows = set(probes) | set(request["fixed"])
    if not set(request["required"]) <= {request["routes"][i] for i in rows}:
        return False
    used = probes if request["pair_scope"] == "probes" else rows
    for a, b in combinations(range(len(request["axes"])), 2):
        def project(m):
            return (m // (2**a) % 2, m // (2**b) % 2)
        possible = {project(m) for m, v in enumerate(request["routes"]) if v is not None}
        if {project(i) for i in used} != possible:
            return False
    return True


class RoutePlans(TestCase):
    def test_a_second_blocker_cannot_discharge_a_route(self):
        req = dict(fixture()[0], routes=[int(bool(i & 4)) for i in range(16)],
                   fixed=[0, 1, 2, 3, 8, 9, 10, 11, 12, 13, 14, 15],
                   required=[0, 1], isolate=["stale", "pause"])
        self.assertEqual(plan(dict(req, isolate=["pause"]))["minimum"], 1)
        offer = plan(req)
        self.assertTrue(any(4 <= m < 8 for m in offer["probes"]))
        self.assertFalse(audit(req, offer)["missing_routes"])
        for bad in (dict(isolate=["other"]), dict(isolate=["pause", "pause"]),
                    dict(routes=[int(i >= 12) for i in range(16)])):
            with self.assertRaises(ValueError):
                plan(dict(req, **bad))
        blocked = supplement(req, offer, req["fixed"], set(req["fixed"] + list(range(4, 8))))
        self.assertEqual(blocked["state"], "NO_UNSEEN_COVER")

    def test_exact_with_exclusions_fixed_and_partial_requirements(self):
        for seed in range(60):
            rng = Random(seed)
            n = rng.randint(2, 4)
            allowed = rng.sample(range(1 << n), rng.randint(1, min(10, 1 << n)))
            table = [rng.randrange(3) if j in allowed else None for j in range(1 << n)]
            req = dict(fixture()[0], axes=list("abcd"[:n]), routes=table,
                       fixed=allowed[:rng.randrange(len(allowed)+1)],
                       required=sorted(set(table)-{None, 2}), budget=seed % 8)
            for scope in ("probes", "suite"):
                req["pair_scope"] = scope
                n_min = next(i for i in range(len(allowed)+1)
                             if any(covers(req, p) for p in combinations(allowed, i)))
                result = plan(req)
                self.assertEqual(result["minimum"], n_min, (seed, scope))
                self.assertEqual(result["state"] == "READY", n_min <= req["budget"])
                self.assertTrue(covers(req, result["probes"]))
                self.assertFalse(audit(req, result)["missing_pairs"])

    def test_budget_tie_and_cutoff_are_different(self):
        req = contract(51067, True)
        self.assertEqual(exhaustive(req), 6)
        self.assertGreater(len(greedy(req, 1024)), 6)
        self.assertEqual(plan(req)["minimum"], 6)
        self.assertEqual(plan(dict(req, budget=5))["state"], "SHORT")
        stopped = plan(dict(req, nodes=0))
        self.assertEqual(stopped["state"], "UNKNOWN")
        self.assertTrue(stopped["limit_hit"])
        self.assertIsNone(stopped["minimum"])
        self.assertEqual(plan(dict(req, nodes=0, budget=7))["state"], "READY")

    def test_audit_refuses_edits_even_if_otherwise_feasible(self):
        req = fixture()[0]
        offer = plan(req)
        for edit in (dict(probes=list(reversed(offer["probes"]))), dict(visited=False),
                     dict(lower=0), dict(extra=1), dict(request="another")):
            with self.assertRaises(ValueError):
                audit(req, dict(offer, **edit))
        with self.assertRaises(ValueError):
            audit(dict(req, budget=9), offer)

    def test_no_unfunded_credit_for_pins(self):
        req = dict(fixture()[0], fixed=list(range(16)), budget=0)
        self.assertEqual(plan(req)["minimum"], 0)
        self.assertEqual(plan(dict(req, pair_scope="probes"))["state"], "SHORT")

    def test_missing_routes_and_unobserved_rows(self):
        req = fixture()[0]
        offer = plan(req)
        used = set(offer["probes"] + req["fixed"])
        self.assertIsNone(supplement(req, offer, used, used))
        blocked = supplement(req, offer, used-{3}, used)
        self.assertEqual(blocked["state"], "NO_UNSEEN_COVER")
        trial = dict(req, routes=[0]*16, required=[0])
        extra = supplement(trial, plan(trial), [], {0})
        self.assertNotIn(0, extra["probes"])
        self.assertTrue(covers(dict(trial, fixed=[]), extra["probes"]))

    def test_untrusted_inputs(self):
        req = fixture()[0]
        for edit in (dict(routes=[None]*16), dict(required=[True]), dict(fixed=[0, 0]),
                     dict(routes=[False]*16), dict(required=[44]), dict(budget=True),
                     dict(nodes=-1), dict(command="never"), dict(axes=["a", "a"])):
            with self.assertRaises(ValueError):
                plan(dict(req, **edit))
