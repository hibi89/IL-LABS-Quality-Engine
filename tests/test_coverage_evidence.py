from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.__main__ import main
from quality_engine.adapter import capture
from quality_engine.contracts import pretty, read
from quality_engine.coverage_design import design
from quality_engine.coverage_evidence import check, export
from quality_engine.coverage_replay import execute, verify
from quality_engine.evaluate import combine


class Evidence(TestCase):
    def setUp(self):
        self.q = read("examples/coverage_flags.json")
        self.p = design(self.q)
        self.expected = read("examples/coverage_answers.json")

    def observe(self,expected=None,fail=False):
        job = export(self.q,self.p,expected)["jobs"]
        run = capture(job,"a" if fail else "b",lambda x: x["A"]&x["C"] if fail else 0)
        return dict(schema=1,project=self.q["id"],source="synthetic",
                    plan_id=job["plan_id"],runs=[run])

    def test_external_equals_direct(self):
        answers = self.expected
        result = export(self.q,self.p,answers)
        key = result["jobs"]["plan_id"]
        self.assertNotIn("expect",str(result["jobs"]))
        self.assertNotIn("hypothesis",str(result["jobs"]))
        self.assertEqual(result["binding"]["design_id"],self.p["design_id"])
        self.assertEqual(key,export(self.q,self.p,dict(answers,cases=answers["cases"][::-1]))["jobs"]["plan_id"])
        direct = execute(self.q,self.p,"b",lambda x:0,lambda x:0,
                         oracle_version=answers["oracle_version"],source="synthetic")
        self.assertEqual(result["jobs"],direct["jobs"])
        a,b = self.observe(answers,True),self.observe(answers)
        self.assertEqual(direct["observations"],b)
        found = check(self.q,self.p,a,"a",answers)
        self.assertEqual(found["findings"]["verdict"],"HOLD")
        self.assertEqual(found["findings"]["results"][0]["status"],"CANDIDATE")
        review = check(self.q,self.p,combine(a,b),"b",answers)
        self.assertEqual(review["coverage"],direct["coverage"])
        self.assertEqual(review["report"]["verdict"],"PASS")
        self.assertTrue(review["report"]["history"][-1]["fixed"])
        self.assertIsNone(review["costs"]["calls"])

    def test_reject_changed_answers_and_bad_keys(self):
        answers = self.expected
        evidence = self.observe(answers)
        changed = deepcopy(answers)
        changed["cases"][0]["expect"] = 1
        for bad in (changed,dict(answers,initial_state="v2"),dict(answers,requirement="other"),
                    dict(answers,oracle_version="v2"),None):
            with self.assertRaises(ValueError):
                check(self.q,self.p,evidence,"b",bad)
        cases = answers["cases"]
        for bad in (dict(answers,cases=cases[:-1]),dict(answers,cases=[cases[0]]*8),
                    dict(answers,variables=answers["variables"][::-1]),
                    dict(answers,run="arbitrary"),dict(answers,oracle_version=None),
                    dict(answers,cases=[dict(row=[True]*8,expect=0),*cases[1:]])):
            with self.assertRaises(ValueError):
                export(self.q,self.p,bad)
        with self.assertRaises(ValueError):
            check(self.q,self.p,evidence,"old",answers)
        with self.assertRaises(ValueError):
            export(self.q,dict(self.p,rows=self.p["rows"][::-1]),answers)
        small = dict(self.q,search_budget=5)
        with self.assertRaises(ValueError):
            export(small,design(small))

    def test_missing_unavailable_duplicate_exploratory(self):
        for expected in (None,self.expected):
            log = self.observe(expected)
            items = log["runs"][0]["observations"]
            del items[0]
            items[0] = dict(id=items[0]["id"],error="unavailable")
            items[1] = dict(id=items[1]["id"],error="timeout")
            result = check(self.q,self.p,log,"b",expected)
            self.assertEqual(result["costs"]["observations"],
                             dict(ACCEPTED=5,REJECTED=0,NOT_RUN=2,ERROR=1))
            self.assertEqual(result["findings"]["verdict"],"HOLD" if expected else "INCONCLUSIVE")
            self.assertEqual(result["findings"]["results"][0]["status"],"INCONCLUSIVE")
            for item in (items[1],dict(id="unknown",value=True)):
                items.append(item)
                with self.assertRaises(ValueError):
                    check(self.q,self.p,log,"b",expected)
                items.pop()
            with self.assertRaises(ValueError):
                check(self.q,self.p,dict(log,source="borrowed"),"b",expected)

    def test_cli(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = root/"p.json"
            spec.write_text(pretty(self.p))
            q = "examples/coverage_flags.json"
            expect = ["--expect","examples/coverage_answers.json"]
            for i,(ops,failed,code) in enumerate(((expect,True,1),(expect,False,0),([],False,3))):
                jobs = root/f"jobs{i}"
                base = [q,str(spec)]
                invocation = ["coverage-jobs",*base,*ops,"--out",str(jobs)]
                self.assertEqual(main(invocation),0)
                self.assertEqual(main(invocation),2)
                path = root/f"e{i}.json"
                path.write_text(pretty(self.observe(self.expected if ops else None,failed)))
                review = ["coverage-check",*base,str(path),"--revision","a" if failed else "b",*ops]
                self.assertEqual(main([*review,"--out",str(root/str(i))]),code)
            null = root/"null.json"
            null.write_text("null")
            self.assertEqual(main(["coverage-jobs",*base,"--expect",str(null),
                                   "--out",str(root/"bad")]),2)
            self.assertFalse((root/"bad").exists())


class ReplayGuards(TestCase):
    def setUp(self):
        self.q = read("examples/coverage_flags.json")
        self.p = design(self.q)

    def run_case(self, callback,oracle=lambda x:0,**kwargs):
        return execute(self.q,self.p,"r",callback,oracle,oracle_version="o",**kwargs)

    def test_mutation_and_oracle_alias(self):
        shared = {}
        original = deepcopy(self.p)
        def oracle(x):
            shared["A"] = x["A"]
            return shared
        def run(x):
            self.p["rows"][0] = [0]*8
            self.q["baseline"] = [1]*8
            return {"A":x["A"]}
        r = self.run_case(run,oracle)
        self.assertEqual(r["findings"]["verdict"],"PASS")
        self.assertEqual([row["row"] for row in r["findings"]["search"]],original["rows"])
        self.assertEqual(r["findings"]["design_id"],original["design_id"])

    def test_skip_and_authorization(self):
        calls = []
        for bad in (dict(skip=[True]),dict(skip=[1,1]),dict(skip="0"),dict(skip=[-1]),
                    dict(repeat="false"),dict(repeat=1),dict(failure_kind={}),dict(rejected=0)):
            with self.assertRaises(ValueError):
                self.run_case(calls.append,**bad)
        self.assertFalse(calls)

    def test_no_merge_and_changed_exception(self):
        r = self.run_case(lambda x:1 if x["A"] else 2)
        f = r["findings"]["results"][0]
        self.assertEqual(f["best"],f["row"])
        self.assertIsNone(f["minimum"])
        self.assertEqual(f["reason"],"ambiguous failure kind")
        classes = iter([KeyError]*8+[IndexError]*8)
        def unstable(x):
            raise next(classes)("private message")
        r = self.run_case(unstable)
        self.assertEqual(r["findings"]["results"][0]["status"],"UNSTABLE")
        self.assertNotIn("private message",str(r))
        r = self.run_case(lambda x:float("nan"),repeat=False)
        self.assertEqual(r["costs"]["errors"],8)

    def test_rejection_and_subset_unknown(self):
        r = self.run_case(lambda x:"no",lambda x:"no",rejected=lambda v:v=="no")
        self.assertEqual(r["costs"]["rejected"],8)
        self.assertEqual(r["coverage"]["valid"]["patterns"]["2"]["count"],0)
        self.assertEqual(r["findings"]["verdict"],"PASS")
        r = self.run_case(lambda x:1 if x["A"] else 1/0)
        f = r["findings"]["results"][0]
        self.assertEqual(f["status"],"REPRODUCED")
        self.assertIsNone(f["minimum"])
        self.assertEqual(f["reason"],"unresolved shrink probe")

    def test_rebuild_from_paid_batches(self):
        from unittest.mock import patch
        r = self.run_case(lambda x:x["A"]&x["C"])
        def assess(data):
            return verify(self.q,self.p,"r",data,lambda x:0,oracle_version="o")
        with patch("quality_engine.coverage_replay.capture",side_effect=AssertionError):
            self.assertEqual(assess(r)["calls"],12)
        for path,value in ((("costs","calls"),11),(("jobs","plan_id"),"unrelated"),
                           (("findings","verdict"),"PASS"),(("findings","followup"),[]),
                           (("coverage","valid","patterns","2","count"),4),
                           (("findings","results",0,"minimum"),"single-axis"),
                           (("findings","followup",0,"observations","runs",0,"observations"),[])):
            data = deepcopy(r)
            part = data
            for key in path[:-1]:
                part = part[key]
            part[path[-1]] = value
            with self.assertRaises(ValueError,msg=path):
                assess(data)
        with self.assertRaises(ValueError):
            verify(self.q,self.p,"r",r,lambda x:1,oracle_version="o")
        for fn in (lambda x:0,lambda x:1/0):
            r = self.run_case(fn,skip=[2])
            self.assertTrue(verify(self.q,self.p,"r",r,lambda x:0,oracle_version="o",
                                   skip=[2])["verified"])
