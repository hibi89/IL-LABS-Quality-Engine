from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from dataclasses import replace

from examples.offline import respond
from examples.auto_study import GRID,trial,validate
from quality_engine.campaign import audit
from quality_engine.campaign_report import render
from quality_engine.contracts import read
from quality_engine.coverage_screen import screen
from quality_engine.exchange import advance
from quality_engine.local_demo import fixture,request
from quality_engine.routing import route


class Routing(TestCase):
    def test_isolation_and_reset(self):
        def probe(j,m):
            return 'ok',(),(bool(m),) if j==0 else ('constant',)
        r=route(probe,2,8,24)
        self.assertEqual(r["decision"]["isolated_blocks"],[0])
        self.assertEqual(r["decision"]["baseline_checks"],[0,1])
        self.assertTrue({1<<i for i in range(8)} <= {m for j,m,*_ in r["trace"] if not j})
        self.assertEqual(r["trace"][:7],route(probe,2,8,7)["trace"])
        self.assertEqual(route(probe,2,8,24,boundary=False,rare=False)["trace"],
                         screen(probe,2,8,24)["trace"])

    def test_exhaustion_and_rejections(self):
        for d in range(2,9):
            def respond(j,m):
                return ("rejected",[],()) if j==0 else ("ok",[],(m!=0,))
            r=route(respond,5,d,5<<d)
            self.assertEqual(len({t[:2] for t in r["trace"]}),5<<d)
            self.assertEqual(r["per_block"],[1<<d]*5)
            self.assertEqual(r["decision"]["incomplete_blocks"],1)
            self.assertNotIn(0,r["decision"]["isolated_blocks"])
        for key in ("boundary","rare","second"):
            with self.assertRaises(ValueError):
                route(self.fail,1,8,8,**{key:1})
        with self.assertRaises(ValueError):
            route(self.fail,5,4,81)

    def test_singletons_and_sparse_second(self):
        def run(j,m):
            return ("error:X",["error:X"],()) if j==0 and m==31 else ("ok",[],(m,))
        result=route(run,8,5,200)
        self.assertGreater(result["decision"]["deep_calls"],0)
        self.assertGreater(result["decision"]["second_calls"],0)
        self.assertEqual(result["decision"]["blocks_with_error"],1)
        def incomplete(j,m):
            return ("unstable",[],()) if j==7 else run(j,m)
        self.assertEqual(route(incomplete,8,5,200)["decision"]["deep_calls"],0)

    def test_campaign_and_exchange(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            spec=request(policy="auto")
            adapter=replace(fixture(),candidate=None)
            self.assertEqual(audit(spec,adapter,root/"local",stop_after=7)["status"],"PAUSED")
            with self.assertRaises(ValueError):
                audit(request(policy="balanced"),adapter,root/"local",resume=True)
            r=audit(spec,adapter,root/"local",resume=True)
            self.assertEqual(r["decision"]["policy"],"auto")
            self.assertIn("자동 검사 전략",render(r))
            self.assertEqual(r["counts"]["FAIL"],2)
            self.assertEqual(audit(spec,adapter,root/"local",resume=True),r)
            q=dict(read("examples/exchange.json"),policy="auto")
            out=advance(q,root/"files")
            for _ in range(q["budget"]):
                if out["status"]!="PAUSED":
                    break
                out=advance(q,root/"files",respond(out["job"]))
            self.assertEqual(out["status"],"HOLD")
            self.assertEqual(out["decision"]["policy"],"auto")

    def test_queued_baseline_not_counted_as_observed(self):
        def probe(j,m):
            return "ok",[],(bool(m),)
        r=route(probe,1,8,3)
        self.assertEqual(r["decision"]["baseline_checks"],[])
        self.assertEqual(route(probe,1,8,4)["decision"]["baseline_checks"],[0])
        self.assertEqual(route(probe,1,8,4)["decision"]["isolated_blocks"],[0])

    def test_study_guards(self):
        self.assertEqual(len(set(GRID)),336)
        with self.assertRaises(ValueError):
            validate([],21030)
        for mode in ("exact","mixed","sparseRandom"):
            original=trial(21030,mode,180,"balanced")
            off=trial(21030,mode,180,"auto-no-rare")
            self.assertEqual(original["task_id"],off["task_id"])
            self.assertEqual(original["paid"],160)
