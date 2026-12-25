"""Audited local, stateless callbacks. No command or target is loaded from JSON."""
from copy import deepcopy
import platform
import time
import tracemalloc

from .adapter import capture
from .contracts import digest, label, require
from .coverage_audit import audit, projections, reference
from .evaluate import evaluate
from .plan import build


def execute(q, plan, revision, adapter, expected=None, *, requirement="flags",
            oracle_version=None, source="local", skip=(), repeat=True, rejected=None,
            state="stateless", failure_kind=None):
    cpu, wall = time.process_time_ns(), time.perf_counter_ns()
    require(audit(q, plan)["verified"] and plan["status"] != "HOLD", "unapproved plan")
    require(source in ("synthetic", "local"), "invalid source")
    label(revision)
    label(requirement)
    label(state)
    if expected is not None:
        label(oracle_version)
    own = not tracemalloc.is_tracing()
    if own:
        tracemalloc.start()
    try:
        files = _run(q, plan, revision, adapter, expected, requirement, oracle_version,
                     source, set(skip), repeat, rejected, state, failure_kind)
        files["costs"].update(cpu_ns=time.process_time_ns()-cpu, wall_ns=time.perf_counter_ns()-wall,
                              traced_peak_bytes=tracemalloc.get_traced_memory()[1],
                              python=platform.python_version(), system=platform.system())
        return files
    finally:
        if own:
            tracemalloc.stop()


def _run(q, design, rev, adapter, oracle, req, version, source, skip, repeat, rejected, state, failure_kind):
    names, rows = q["variables"], design["rows"]
    require(skip <= set(range(len(rows))), "invalid omitted index")
    binding = dict(design_id=design["design_id"], requirement=req, oracle_version=version,
                   initial_state=state)
    trace, results = [], []
    costs = dict(search=0, confirmation=0, shrink=0, retries=0, rejected=0, errors=0,
                 nodes=design.get("nodes", 0))
    used, valid = [], []

    def batch(points, phase, omit=()):
        data = [dict(zip(names, r)) for r in points]
        if oracle is not None:
            cases = [dict(input=x, expect=oracle(x.copy())) for x in data]
            spec = dict(schema=1, project=q["id"], checks=[
                dict(id="r."+digest(binding), part="functional", cases=cases)])
            fixed = build(spec)
            jobs = fixed.request()
        else:
            jobs = dict(schema=1, project=q["id"], plan_id=digest([binding, data]),
                        jobs=[dict(id=f"probe/{i:04d}", input=x) for i,x in enumerate(data,1)])
        selected = [j for i,j in enumerate(jobs["jobs"]) if i not in omit]
        costs[phase] += len(selected)
        run = capture(dict(jobs, jobs=selected), rev, adapter)
        evidence = dict(schema=1, project=q["id"], source=source, plan_id=jobs["plan_id"], runs=[run])
        report = evaluate(fixed, evidence, rev) if oracle is not None else None
        lookup = {x["id"]:x for x in run["observations"]}
        checks = []
        for i, job in enumerate(jobs["jobs"]):
            item = lookup.get(job["id"])
            detail = report["details"][i] if report else None
            if item is None:
                status = "NOT_RUN"
            elif "error" in item:
                status = "ERROR"
                costs["errors"] += 1
            elif rejected and rejected(deepcopy(item["value"])):
                status = "REJECTED"
                costs["rejected"] += 1
            else:
                status = "ACCEPTED"
            if status != "NOT_RUN":
                used.append(points[i])
            if status == "ACCEPTED":
                valid.append(points[i])
            kind = None
            if failure_kind and detail and detail["status"] == "FAIL":
                kind = label(failure_kind(deepcopy(job["input"]),deepcopy(item)))
            checks.append(dict(row=points[i], actual=item, observation=status, kind=kind,
                               expected=cases[i]["expect"] if detail else None,
                               issues=detail["issues"] if detail else [], phase=phase))
        trace.append(dict(jobs=jobs, observations=evidence, checks=checks))
        return checks, report

    first, report = batch(rows, "search", skip)
    left = q["confirmation_budget"] if repeat else 0
    for check in first:
        if not check["issues"] and report:
            continue
        finding = dict(check, status="INCONCLUSIVE", repeats=0, path=[], minimum=None)
        results.append(finding)
        if not report or check["observation"] == "NOT_RUN":
            finding["reason"] = "missing oracle or observation"
            continue
        finding.update(status="CANDIDATE", reason="confirmation disabled or insufficient")
        if left < 2:
            continue
        original = check["row"]
        again = [batch([original], "confirmation")[0][0] for _ in range(2)]
        left -= 2
        finding["repeats"] = 2
        def signature(x):
            return digest([x["expected"], x["observation"], x["issues"], x["kind"],
                           {k:v for k,v in x["actual"].items() if k != "id"}])
        if any(signature(x) != signature(check) for x in again):
            finding.update(status="UNSTABLE", reason="changed replay")
            continue
        finding.update(status="REPRODUCED", reason="single-axis check incomplete")
        current = original
        while True:
            for i, bit in enumerate(current):
                if bit == q["baseline"][i]:
                    continue
                trial = current.copy()
                trial[i] ^= 1
                if q["rules"]:
                    from .feasible_pairs import legal
                    if not legal(q, trial):
                        continue
                if not left:
                    break
                probe = batch([trial], "shrink")[0][0]
                left -= 1
                finding["path"].append(probe)
                if all(probe[k] == check[k] for k in ("issues", "observation", "kind")):
                    current = trial
                    break
                if probe["observation"] in ("ERROR", "REJECTED"):
                    finding["reason"] = "unresolved shrink probe"
                    break
            else:
                finding.update(minimum="single-axis", reason=None)
                break
            if not left or finding["reason"] == "unresolved shrink probe":
                break
        finding["best"] = current
    costs["retries"] = costs["confirmation"]  # overlapping metric, not an additional charge
    costs["calls"] = costs["search"] + costs["confirmation"] + costs["shrink"]
    base = reference(names)
    return dict(jobs=trace[0]["jobs"], observations=trace[0]["observations"],
                coverage=dict(planned=design["coverage"], executed=projections(q, used, base),
                              valid=projections(q, valid, base)),
                findings=dict(binding, revision=rev, plan_id=trace[0]["jobs"]["plan_id"],
                              verdict=report["verdict"] if report else "INCONCLUSIVE",
                              results=results, followup=trace[1:], search=first), costs=costs)
