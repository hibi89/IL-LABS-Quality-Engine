"""Bound the tradeoff on all 256 single-point faults and replay every changed prefix."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .change_study import project
from .change_confirmation_study import controls
from quality_engine.change_adapter import Target
from quality_engine.change_run import run, verify
from quality_engine.contracts import digest, pretty, require


def check(directory, effort, fault=None, occurrence=1):
    spec = project("auto")
    rules = dict(schema="qe-oracle/1", spec_id=digest(spec), version="1", source="constant",
                 rules=[dict(id="R1", flow="probe", field="code", expected=0)])
    visits = Counter()

    def response(job, timeout_ms):
        m = int(job["case"].split(".")[-1])
        visits[m] += 1
        return {"code": int(m == fault and visits[m] >= occurrence)}

    adapter = Target("blind", digest([fault, occurrence]), response)
    result = run(spec, rules, [adapter], directory, seed=75000, effort=effort,
                 policy="auto", budget=32)
    require(result == verify(directory)[1] and sum(visits.values()) == result["costs"]["calls"]
            and not result["stop"], "unexpected run")
    return result, visits


def exhaustive(out, *, full=False):
    out = Path(out)
    out.mkdir(exist_ok=False, parents=True)
    totals = {}
    for effort in ("strict", "triage"):
        path = out/effort
        normal, clean = check(path/"clean", effort)
        require(normal["verdict"] == "PASS", "normal control failed")
        summary = {}
        for occurrence, kind in ((1, "persistent"), (2, "second_only")):
            hits, executed, unchanged = [], [], []
            for mask in range(256):
                # Until a different reply the complete trace equals the clean prefix.
                # If the necessary occurrence never happens, induction gives the same
                # trace through the last call. Also execute one such negative control.
                reached = clean[mask] >= occurrence
                if not reached:
                    unchanged.append(mask)
                    if len(unchanged) > 1 and not full:
                        continue
                result, visits = check(path/f"{kind}-{mask}", effort, mask, occurrence)
                executed.append(mask)
                if reached:
                    hits.append(mask)
                    code, category = (("HOLD", "violation") if occurrence == 1 else
                                      ("INCOMPLETE", "flaky"))
                    require(result["counts"].get(category) == 1 and result["verdict"] == code
                            and visits[mask] == 2, "lost a detectable signal")
                else:
                    require(visits == clean and result["cases"] == normal["cases"]
                            and result["verdict"] == "PASS", "unexpected prefix change")
            expected = controls(effort, 16)["distinct" if occurrence == 1 else "repeated"]
            require(len(hits) == expected and len(hits)+len(unchanged) == 256, "wrong exposure")
            summary[kind] = dict(signals=hits, unchanged=unchanged, executions=executed)
            print(effort, kind, len(hits), "of 256, direct trials", len(executed), flush=True)
        totals[effort] = summary
    (out/"controls.json").write_text(pretty(totals), encoding="utf8")
    return totals


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--full", action="store_true",
                        help="also execute every provably unchanged trace")
    args = parser.parse_args()
    exhaustive(args.out, full=args.full)
