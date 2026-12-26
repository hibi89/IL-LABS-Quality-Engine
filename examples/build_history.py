"""Replay one real QE reporting bug. Run only on a trusted local QE checkout."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from zipfile import ZipFile

from quality_engine.contracts import decode_json, digest, pretty, require
from quality_engine.plan_events import accept_batch, test_plan

BUILDS = ("e04d91bae86fe497a6c14bd980d7abc060eae54e",
          "21ccf5b9042544a91e0bc44336ef67f90fb4eec4",
          "6057e47c054c77b20c6cea57916d43cd548b050f",
          "cdd51d660013facabeed1c8351bc9e1729a6963b")
ROOT = Path(__file__).resolve().parents[1]
# No paths or commands supplied by input files. The worker sees no expected results.
WORKER = """
import json, sys
sys.path.insert(0, ".")
from quality_engine.routing import route
trace = []
def probe(j, m):
    trace.append([j, m])
    return "ok", [], (bool(m),)
decision = route(probe, 1, 8, int(sys.argv[1]), seed=0)["decision"]
print(json.dumps([trace, decision["baseline_checks"]]))
"""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def replay(folder, budget):
    raw = subprocess.check_output([sys.executable, "-I", "-B", "-c", WORKER, str(budget)],
                                  cwd=folder, timeout=30)
    return decode_json(raw)


def assess(samples, budget):
    # Local control from the frozen callback sequence, independent of routing internals.
    expected_trace = [[0, 255], [0, 30], [0, 225], [0, 0]][:budget]
    if len(samples) != 2 or samples[0] != samples[1] or samples[0][0] != expected_trace:
        return "unknown"
    return "pass" if samples[0][1] == ([0] if budget == 4 else []) else "failure"


def history(outcomes):
    last = None
    fixed = False
    for outcome in outcomes:
        state = outcome
        if outcome == "failure" and fixed:
            state = "recurrence"
            fixed = False
        elif outcome == "pass" and last == "failure":
            state = "fix_confirmed"
            fixed = True
        if outcome != "unknown":
            last = outcome
        yield state


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    engine = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    rows = []
    for build in BUILDS:
        context = dict(run_id=out.name + "-" + build[:8], tenant_alias="lab",
                       source_kind="synthetic", input_version="plateau-v1",
                       policy_version="auto-v1", build_ref=build, engine_version=engine,
                       plan_version="baseline-v1", seed=0)
        plans = [test_plan(context, event_id=context["run_id"] + "-" + str(n),
                           case_id="calls-" + str(n), observed_at=now(),
                           budget=2*n, reason="fixed") for n in (3, 4)]
        plans = accept_batch(plans, context)
        (out / (build + ".plans.json")).write_text(pretty(plans), encoding="utf8")
        with TemporaryDirectory() as tmp:
            archive = Path(tmp) / "snapshot.zip"
            subprocess.run(["git", "archive", "--format=zip", "-o", str(archive),
                            build, "quality_engine"], cwd=ROOT, check=True)
            with ZipFile(archive) as snapshot:
                snapshot.extractall(tmp)
            for plan in plans:
                budget = plan["budget"] // 2
                samples = []
                start = perf_counter_ns()
                try:
                    for _ in range(2):
                        samples.append(replay(tmp, budget))
                except (subprocess.SubprocessError, ValueError, OSError):
                    pass  # Missing or interrupted observation cannot confirm a fix.
                rows.append(dict(plan_ref=plan["event_id"], case_id=plan["case_id"],
                                 build_ref=build, samples=samples, observed_at=now(),
                                 duration_ms=(perf_counter_ns()-start)//1_000_000,
                                 evidence_ref=digest([plan, samples]),
                                 outcome=assess(samples, budget)))
    for case in ("calls-3", "calls-4"):
        group = [row for row in rows if row["case_id"] == case]
        for row, state in zip(group, history(r["outcome"] for r in group)):
            row["state"] = state
        print(case, [row["state"] for row in group])
    (out / "local-history.json").write_text(pretty(rows), encoding="utf8")
    require([row["state"] for row in rows] ==
            ["failure", "pass", "fix_confirmed", "pass", "pass", "pass", "pass", "pass"],
            "historical controls incomplete or changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    run(parser.parse_args().out)
