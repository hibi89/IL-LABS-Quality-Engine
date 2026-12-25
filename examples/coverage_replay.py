"""One stateless truth-table example and its repaired copy."""
import argparse
from pathlib import Path

from quality_engine.__main__ import write_new
from quality_engine.contracts import pretty, read, require
from quality_engine.coverage_replay import execute
from quality_engine.adapter import capture
from quality_engine.plan import build
from quality_engine.evaluate import evaluate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("request")
    parser.add_argument("plan")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    q, plan = read(args.request), read(args.plan)
    require(q["variables"] == list("ABCDEFGH") and not args.out.exists(), "need flags and new folder")
    files, regression = {}, []
    for name, callback in [("before", lambda x: x["A"] & x["C"]),
                           ("after", lambda x: 0)]:
        result = execute(q, plan, name, callback, lambda x: 0,
                         oracle_version="always-zero-v1", source="synthetic")
        print(name, result["findings"]["verdict"], result["costs"]["calls"])
        files.update({name+"/"+k+".json":pretty(v) for k,v in result.items()})
        if name == "before":
            regression = [f["best"] for f in result["findings"]["results"]
                          if f.get("best") and f["best"] not in plan["rows"]]
        elif regression:
            # Extra fixed checks use an explicit, separate cap beyond the search budget.
            cases = [dict(input=dict(zip(q["variables"],r)),expect=0) for r in regression]
            fixed = build(dict(schema=1,project=q["id"],checks=[
                dict(id="shrunk."+plan["design_id"],part="functional",cases=cases)]))
            evidence = dict(schema=1,project=q["id"],plan_id=fixed.fingerprint,
                            source="synthetic",runs=[capture(fixed.request(),name,callback)])
            files["after/regression.json"] = pretty(dict(calls=len(cases),jobs=fixed.request(),
                observations=evidence,report=evaluate(fixed,evidence,name)))
            print("additional fixed regression",len(cases))
    write_new(args.out, files)


if __name__ == "__main__":
    main()
