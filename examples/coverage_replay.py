"""One stateless truth-table example and its repaired copy."""
import argparse
from pathlib import Path

from quality_engine.__main__ import write_new
from quality_engine.contracts import pretty, read, require
from quality_engine.coverage_replay import execute


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("request")
    parser.add_argument("plan")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    q, plan = read(args.request), read(args.plan)
    require(q["variables"] == list("ABCDEFGH") and not args.out.exists(), "need flags and new folder")
    files = {}
    for name, callback in [("before", lambda x: x["A"] & x["C"]),
                           ("after", lambda x: 0)]:
        result = execute(q, plan, name, callback, lambda x: 0,
                         oracle_version="always-zero-v1", source="synthetic")
        print(name, result["findings"]["verdict"], result["costs"]["calls"])
        files.update({name+"/"+k+".json":pretty(v) for k,v in result.items()})
    write_new(args.out, files)


if __name__ == "__main__":
    main()
