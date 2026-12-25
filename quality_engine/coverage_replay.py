"""Audited local, stateless callbacks. No command or target is loaded from JSON."""
import platform
import re
import time
import tracemalloc

from .adapter import capture
from .contracts import canonical, decode_json, digest, keys, label, require
from .coverage_evidence import compile_batch, freeze, identity, measured, review_batch


def _prepare(q,plan,revision,expected,requirement,oracle_version,source,skip,repeat,
             rejected,state,failure_kind):
    q,plan = freeze(q,plan)
    require(source in ("synthetic", "local"), "invalid source")
    label(revision)
    require(type(repeat) is bool,"invalid repeat flag")
    require(all(x is None or callable(x) for x in (expected,rejected,failure_kind)),
            "expected trusted local callbacks")
    require(type(skip) in (list,tuple,set,frozenset,range) and
            all(type(i) is int and 0<=i<len(plan["rows"]) for i in skip) and
            len(set(skip))==len(skip),"invalid omitted index")
    binding = identity(plan,requirement,label(oracle_version) if expected is not None else None,state)
    return q,plan,revision,expected,binding,source,set(skip),repeat,rejected,failure_kind


def execute(q, plan, revision, adapter, expected=None, *, requirement="flags",
            oracle_version=None, source="local", skip=(), repeat=True, rejected=None,
            state="stateless", failure_kind=None):
    cpu, wall = time.process_time_ns(), time.perf_counter_ns()
    require(callable(adapter),"invalid adapter")
    args = _prepare(q,plan,revision,expected,requirement,oracle_version,source,skip,
                    repeat,rejected,state,failure_kind)
    def collect(jobs):
        errors = []
        def instrument(x):
            try:
                value = decode_json(canonical(adapter(x)))
            except Exception as exc:
                errors.append(digest([type(exc).__module__,type(exc).__qualname__]))
                raise
            errors.append(None)
            return value
        return capture(jobs,revision,instrument),errors
    own = not tracemalloc.is_tracing()
    if own:
        tracemalloc.start()
    try:
        files = _run(collect,*args)
        files["costs"].update(cpu_ns=time.process_time_ns()-cpu, wall_ns=time.perf_counter_ns()-wall,
                              traced_peak_bytes=tracemalloc.get_traced_memory()[1],
                              traced_peak_scope="execution" if own else "existing_tracer",
                              python=platform.python_version(), system=platform.system())
        return files
    finally:
        if own:
            tracemalloc.stop()


def _run(collect,q,design,rev,oracle,binding,source,skip,repeat,rejected,failure_kind):
    rows = design["rows"]
    trace, results = [], []
    costs = dict(search=0, confirmation=0, shrink=0, retries=0, rejected=0, errors=0,
                 nodes=design.get("nodes", 0))

    def batch(points, phase, omit=()):
        fixed,jobs = compile_batch(q,binding,points,oracle)
        selected = [j for i,j in enumerate(jobs["jobs"]) if i not in omit]
        costs[phase] += len(selected)
        run,errors = collect(dict(jobs,jobs=selected))
        evidence = dict(schema=1, project=q["id"], source=source, plan_id=jobs["plan_id"], runs=[run])
        checks,report = review_batch(fixed,jobs,evidence,rev,points,phase,rejected,failure_kind)
        tags = {j["id"]:tag for j,tag in zip(selected,errors,strict=True)}
        for check in checks:
            if check["observation"]=="ERROR":
                costs["errors"] += 1
                tag = tags[check["actual"]["id"]]
                require(type(tag) is str and re.fullmatch("[0-9a-f]{64}",tag),"invalid exception ID")
                check["exception_id"] = tag
            elif check["observation"]=="REJECTED":
                costs["rejected"] += 1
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
            return digest([x["expected"], x["observation"], x["issues"], x["kind"],x.get("exception_id"),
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
                same = all(probe.get(k)==check.get(k)
                           for k in ("issues","observation","kind","exception_id"))
                if same and failure_kind is None and signature(probe)!=signature(check):
                    finding["reason"] = "ambiguous failure kind"
                    break
                if same:
                    current = trial
                    break
                if probe["observation"] in ("ERROR", "REJECTED"):
                    finding["reason"] = "unresolved shrink probe"
                    break
            else:
                finding.update(minimum="single-axis", reason=None)
                break
            if not left or finding["reason"] in ("unresolved shrink probe","ambiguous failure kind"):
                break
        finding["best"] = current
    costs["retries"] = costs["confirmation"]  # overlapping metric, not an additional charge
    costs["calls"] = costs["search"] + costs["confirmation"] + costs["shrink"]
    require(costs["search"]<=q["search_budget"] and
            costs["confirmation"]+costs["shrink"]<=q["confirmation_budget"],"call cap exceeded")
    return dict(jobs=trace[0]["jobs"], observations=trace[0]["observations"],
                coverage=measured(q,design,[c for t in trace for c in t["checks"]]),
                findings=dict(binding,revision=rev,source=source,plan_id=trace[0]["jobs"]["plan_id"],
                              evidence_id=digest([t["observations"] for t in trace]),
                              repeat=repeat,skipped=sorted(skip),seed=q["seed"],
                              verdict=report["verdict"] if report else "INCONCLUSIVE",
                              results=results, followup=trace[1:], search=first), costs=costs)

def verify(q, plan, revision, files, expected=None, *, requirement="flags",
           oracle_version=None, source="local", skip=(), repeat=True, rejected=None,
           state="stateless", failure_kind=None):
    """Recompute local replay receipts without calling a product. No authenticity claim."""
    args = _prepare(q,plan,revision,expected,requirement,oracle_version,source,skip,
                    repeat,rejected,state,failure_kind)
    keys(files,["jobs","observations","coverage","findings","costs"])
    f = files["findings"]
    require(type(f) is dict and type(f.get("search")) is list and type(f.get("followup")) is list,
            "invalid follow-up evidence")
    batches = [(files["observations"],f["search"])]
    for step in f["followup"]:
        keys(step,["jobs","observations","checks"])
        batches.append((step["observations"],step["checks"]))
    position = 0
    def collect(jobs):
        nonlocal position
        require(position<len(batches),"absent replay batch")
        evidence,checks = batches[position]
        position += 1
        keys(evidence,["schema","project","source","plan_id","runs"])
        require(type(evidence["runs"]) is list and len(evidence["runs"])==1 and
                type(checks) is list and all(type(c) is dict and "actual" in c for c in checks),
                "invalid batch")
        run, = evidence["runs"]
        keys(run,["revision","observations"])
        observed = run["observations"]
        require(type(observed) is list and all(type(item) is dict for item in observed)
                and [j["id"] for j in jobs["jobs"]]==[r.get("id") for r in observed],
                "unpaid, missing or reordered calls")
        tags = [c.get("exception_id") for c in checks if c["actual"] is not None]
        return run,tags
    rebuilt = _run(collect,*args)
    require(position==len(batches),"unexpected replay batch")
    metrics = ("cpu_ns","wall_ns","traced_peak_bytes","traced_peak_scope","python","system")
    costs = files["costs"]
    keys(costs,[*rebuilt["costs"],*metrics])
    require(all(type(costs[k]) is int and costs[k]>=0 for k in metrics[:3]) and
            all(type(costs[k]) is str and costs[k] for k in metrics[3:]),"invalid measurements")
    reported = dict(files,costs={k:v for k,v in costs.items() if k not in metrics})
    require(canonical(reported)==canonical(rebuilt),"replay receipt mismatch")
    return dict(verified=True,scope="consistency_only",batches=position,
                calls=rebuilt["costs"]["calls"],evidence_id=rebuilt["findings"]["evidence_id"],
                verdict=rebuilt["findings"]["verdict"])
