from unittest import TestCase
from tempfile import TemporaryDirectory
from pathlib import Path
from examples.route_demo import fixture, target
from quality_engine.routes import Catalog, preflight, run, verify, plan


class CatalogTests(TestCase):
    def setUp(self):
        _, self.spec, self.oracle = fixture()
        self.oracle["rules"].pop(0)
        self.samples = {f"dispatch.{m}": [dict(events=["get", "get"], counts={"refs": n})
                                        for n in ([2, 7] if m == 3 else [1, 1])]
                        for m in range(16)}
        self.c = Catalog(self.spec, self.samples)

    def test_invalid_samples(self):
        for bad in (True, -1, 1.0, 1):
            self.samples["dispatch.3"][0]["counts"]["refs"] = bad
            with self.assertRaises(ValueError):
                Catalog(self.spec, self.samples)
        self.samples.pop("dispatch.3")
        with self.assertRaises(ValueError):
            Catalog(self.spec, self.samples)

    def test_unknown_and_missing(self):
        for events, counts in [(["get"], {"refs": 2}), (["get", "get"], {"refs": 0})]:
            self.assertEqual(self.c.observe(events, counts, {"items": 1})["route"], -1)
        for fields in ({}, {"refs": None}):
            with self.assertRaises(ValueError):
                self.c.observe(["get"], fields, {"items": 1})

    def test_bind_and_replay(self):
        req = self.c.request(10)
        offer = plan(req)
        oracle = self.c.rules(self.oracle)
        def query(job, ms):
            v = target("duplicate").call(job, ms)
            n = 3 if v.pop("route") == 2 else 1
            return ["get", "get"], {"refs": n}, v
        targets = [self.c.target("duplicate", "v1", query)]
        args = req, offer, self.spec, oracle, targets
        p = preflight(*args, calls=64)
        self.assertEqual(len(req["fixed"]), 2)
        self.assertIn(int(p["independent"][0].split(".")[1]), req["fixed"])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/"r"
            r = run(*args, root, expect_scope=p["scope"], calls=64)
            self.assertEqual(verify(root, expect_scope=p["scope"]), r)
            self.assertEqual(r["coverage"]["business_failures"], [3])
        with self.assertRaises(ValueError):
            preflight(*args[:-1], [target("clean")], calls=64)
        oracle["rules"][-1]["id"] = "wrong"
        with self.assertRaises(ValueError):
            preflight(*args, calls=64)
