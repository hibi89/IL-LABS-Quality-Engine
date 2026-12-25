"""Local v1 jobs and evaluation for independently audited binary plans."""
from copy import deepcopy

from .contracts import canonical, digest, keys, label, require
from .coverage_audit import audit, projections, reference
from .evaluate import evaluate
from .plan import build


def freeze(request, submitted):
    q, plan = deepcopy(request), deepcopy(submitted)
    require(audit(q,plan)["verified"] and plan["status"]!="HOLD", "unapproved plan")
    return q,plan


def identity(design, requirement, version, state):
    if version is not None:
        label(version)
    return dict(design_id=design["design_id"],requirement=label(requirement),
                oracle_version=version,initial_state=label(state))


def compile_batch(q, binding, points, oracle):
    data = [dict(zip(q["variables"],r)) for r in points]
    if oracle is None:
        jobs = dict(schema=1,project=q["id"],plan_id=digest([binding,data]),
                    jobs=[dict(id=f"probe/{i:04d}",input=x) for i,x in enumerate(data,1)])
        return None,jobs
    # A trusted callback can reuse the same mutable result across requests.
    cases = [dict(input=x,expect=deepcopy(oracle(x.copy()))) for x in data]
    fixed = build(dict(schema=1,project=q["id"],checks=[
        dict(id="r."+digest(binding),part="functional",cases=cases)]))
    return fixed,fixed.request()


def _unscored(jobs, evidence, rev):
    """Validate exploratory responses without constructing any expected values."""
    keys(evidence,["schema","project","plan_id","source","runs"])
    require(type(evidence["schema"]) is int and evidence["schema"]==1 and
            evidence["project"]==jobs["project"] and evidence["plan_id"]==jobs["plan_id"],
            "wrong exploratory plan")
    require(evidence["source"] in ("local","synthetic"),"invalid source")
    require(type(evidence["runs"]) is list and len(evidence["runs"])==1,
            "one exploratory revision required")
    run, = evidence["runs"]
    keys(run,["revision","observations"])
    require(run["revision"]==label(rev) and type(run["observations"]) is list,"invalid revision")
    remaining = {j["id"] for j in jobs["jobs"]}
    for item in run["observations"]:
        require(type(item) is dict and type(item.get("id")) is str and item["id"] in remaining,
                "unknown or duplicate observation")
        remaining.remove(item["id"])
        if "error" in item:
            keys(item,["id","error"])
            require(item["error"] in ("timeout","crash","unavailable"),"unrecognized error")
        else:
            keys(item,["id","value"])
            canonical(item["value"])


def review_batch(fixed, jobs, evidence, rev, points, phase, rejected=None, failure_kind=None):
    if fixed is None:
        _unscored(jobs,evidence,rev)
        report = None
    else:
        report = evaluate(fixed,evidence,rev)
    run = evidence["runs"][-1]
    lookup = {x["id"]:x for x in run["observations"]}
    checks = []
    for i,job in enumerate(jobs["jobs"]):
        item = lookup.get(job["id"])
        detail = report["details"][i] if report else None
        if item is None or item.get("error")=="unavailable":
            status = "NOT_RUN"
        elif "error" in item:
            status = "ERROR"
        else:
            domain = rejected(deepcopy(item["value"])) if rejected is not None else False
            require(type(domain) is bool,"rejection predicate must be boolean")
            status = "REJECTED" if domain else "ACCEPTED"
        kind = None
        if failure_kind is not None and detail and detail["status"]=="FAIL":
            kind = label(failure_kind(deepcopy(job["input"]),deepcopy(item)))
        checks.append(dict(row=points[i],actual=item,observation=status,kind=kind,
                           expected=fixed.oracle[job["id"]]["expect"] if detail else None,
                           issues=detail["issues"] if detail else [],phase=phase))
    return checks,report


def measured(q, design, checks):
    base = reference(q["variables"])
    used = [r["row"] for r in checks if r["observation"]!="NOT_RUN"]
    valid = [r["row"] for r in checks if r["observation"]=="ACCEPTED"]
    return dict(planned=design["coverage"],executed=projections(q,used,base),
                valid=projections(q,valid,base))


def _external(q, plan, expected):
    if expected is None:
        binding = identity(plan,"flags",None,"stateless")
        fixed,jobs = compile_batch(q,binding,plan["rows"],None)
    else:
        keys(expected,["schema","project","variables","requirement","oracle_version",
                       "initial_state","cases"])
        require(expected["schema"]=="coverage-expect/1" and expected["project"]==q["id"] and
                expected["variables"]==q["variables"],"expectation contract mismatch")
        binding = identity(plan,expected["requirement"],label(expected["oracle_version"]),
                           expected["initial_state"])
        cases = expected["cases"]
        require(type(cases) is list and len(cases)==len(plan["rows"]),"need one expectation per row")
        answers = {}
        for case in cases:
            keys(case,["row","expect"])
            row = canonical(case["row"])
            require(row not in answers,"duplicate expectation")
            answers[row] = case["expect"]
        require(set(answers)==set(map(canonical,plan["rows"])),"wrong expectation rows")
        def lookup(x):
            return answers[canonical([x[k] for k in q["variables"]])]
        fixed,jobs = compile_batch(q,binding,plan["rows"],lookup)
    return dict(binding,plan_id=jobs["plan_id"]),fixed,jobs


def export(request, submitted, expected=None):
    """Deliver only jobs.json to the program under test."""
    q,plan = freeze(request,submitted)
    binding,_,jobs = _external(q,plan,expected)
    return dict(jobs=jobs,binding=binding)


def check(request, submitted, evidence, rev, expected=None):
    """Read a v1 file. Missing evidence is never inferred to be a paid call."""
    q,plan = freeze(request,submitted)
    binding,fixed,jobs = _external(q,plan,expected)
    checks,report = review_batch(fixed,jobs,evidence,rev,plan["rows"],"search")
    results = []
    for row in checks:
        if report and not row["issues"]:
            continue
        assessed = report is not None and row["observation"]!="NOT_RUN"
        results.append(dict(row,status="CANDIDATE" if assessed else "INCONCLUSIVE",
                            reason="external search only" if assessed else "missing oracle or observation",
                            repeats=0,path=[],minimum=None))
    counts = {s:sum(r["observation"]==s for r in checks)
              for s in ("ACCEPTED","REJECTED","ERROR","NOT_RUN")}
    files = dict(coverage=measured(q,plan,checks),
                 findings=dict(binding,revision=rev,source=evidence["source"],
                    evidence_id=digest(evidence),verdict=report["verdict"] if report else "INCONCLUSIVE",
                    results=results,followup=[],search=checks),
                 costs=dict(scope="latest_evidence_only",observations=counts,calls=None,
                            external_timing=None,nodes=plan.get("nodes",0)))
    if report:
        files["report"] = report
    return files
