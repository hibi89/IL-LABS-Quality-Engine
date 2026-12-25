"""One stateless truth-table example and its repaired copy."""
import argparse
from pathlib import Path

from quality_engine.__main__ import write_new
from quality_engine.contracts import canonical, pretty, read, require
from quality_engine.coverage_replay import execute,verify
from quality_engine.adapter import capture
from quality_engine.plan import build
from quality_engine.evaluate import evaluate


def extra(q,plan,rows):
    cases = [dict(input=dict(zip(q["variables"],r)),expect=0) for r in rows]
    return build(dict(schema=1,project=q["id"],checks=[
        dict(id="shrunk."+plan["design_id"],part="functional",cases=cases)]))


def points(plan,result):
    return [f["best"] for f in result["findings"]["results"]
            if f.get("best") and f["best"] not in plan["rows"]]


def inspect(q,plan,root):
    for name in ("before","after"):
        result = {k:read(root/name/(k+".json"))
                  for k in ("jobs","observations","coverage","findings","costs")}
        proof = verify(q,plan,name,result,lambda x:0,
                       oracle_version="always-zero-v1",source="synthetic")
        print("verified",name,proof["verdict"],proof["calls"])
        if name=="before":
            regression = points(plan,result)
    path = root/"after/regression.json"
    if regression:
        fixed = extra(q,plan,regression)
        data = read(path)
        require(type(data) is dict and "observations" in data,"missing regression observations")
        log = data["observations"]
        report = evaluate(fixed,log,"after")
        require(len(log["runs"])==1 and log["source"]=="synthetic" and
                len(log["runs"][0]["observations"])==len(regression) and
                canonical(data)==canonical(dict(calls=len(regression),jobs=fixed.request(),
                                                observations=log,report=report)),"regression drift")
        print("verified additional regression",report["verdict"],len(regression))
    else:
        require(not path.exists(),"unexpected regression")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("request")
    parser.add_argument("plan")
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--out",type=Path)
    destination.add_argument("--verify",type=Path,help="check existing receipts without calling the adapter")
    args = parser.parse_args()
    q, plan = read(args.request), read(args.plan)
    require(q["variables"] == list("ABCDEFGH"), "need flags")
    if args.verify:
        inspect(q,plan,args.verify)
        return
    require(not args.out.exists(), "need new folder")
    files, regression = {}, []
    for name, callback in [("before", lambda x: x["A"] & x["C"]),
                           ("after", lambda x: 0)]:
        result = execute(q, plan, name, callback, lambda x: 0,
                         oracle_version="always-zero-v1", source="synthetic")
        print(name, result["findings"]["verdict"], result["costs"]["calls"])
        files.update({name+"/"+k+".json":pretty(v) for k,v in result.items()})
        if name == "before":
            regression = points(plan,result)
        elif regression:
            # Extra fixed checks use an explicit, separate cap beyond the search budget.
            fixed = extra(q,plan,regression)
            evidence = dict(schema=1,project=q["id"],plan_id=fixed.fingerprint,
                            source="synthetic",runs=[capture(fixed.request(),name,callback)])
            files["after/regression.json"] = pretty(dict(calls=len(regression),jobs=fixed.request(),
                observations=evidence,report=evaluate(fixed,evidence,name)))
            print("additional fixed regression",len(regression))
    write_new(args.out, files)
    inspect(q,plan,args.out)


if __name__ == "__main__":
    main()
