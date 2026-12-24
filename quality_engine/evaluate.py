"""Compare actual observations, including business facts and physical UI measurements."""
from collections import Counter, defaultdict
from fractions import Fraction

from .contracts import canonical, digest, keys, label, number, require
from .reasons import reason_issues
from .math_tools import cosine, trajectory


def compare(rule, item):
    if item is None:
        return {"status": "NOT_RUN", "issues": ["missing_evidence"]}
    if "error" in item:
        keys(item, ["id", "error"])
        require(item["error"] in ("timeout", "crash", "unavailable"), "unknown adapter error")
        state = "NOT_RUN" if item["error"] == "unavailable" else "FAIL"
        return {"status": state, "issues": [item["error"]]}
    keys(item, ["id", "value"])
    actual = item["value"]
    result = {"issues": []}
    issues = result["issues"]
    bands = rule["bands"]
    if "reasons" in rule:
        issues.extend(reason_issues(rule["reasons"], rule["expect"], actual))
    elif bands is None:
        if canonical(rule["expect"]) != canonical(actual):
            issues.append("value_mismatch")
    else:
        keys(actual, ["facts", "metrics"])
        if canonical(actual["facts"]) != canonical(rule["expect"]):
            issues.append("wrong_facts")
        metrics = actual["metrics"]
        keys(metrics, bands.keys())
        ratios, delta = [], {}
        for name, (target, tolerance) in sorted(bands.items()):
            measured = number(metrics[name])
            ratios.append(measured / target)
            if abs(measured - target) > tolerance:
                delta[name] = measured - target
        result["cosine"] = cosine(ratios, [1] * len(ratios))
        if delta:
            issues.append("outside_band")
            result["delta"] = delta
    result["status"] = "FAIL" if issues else "PASS"
    return result


def summarize(details):
    groups = defaultdict(dict)
    counts = defaultdict(Counter)
    for row in details:
        part, req = row["part"], row["requirement"]
        passed = row["status"] == "PASS"
        groups[part][req] = groups[part].get(req, True) and passed
        counts[part][row["status"]] += 1
    parts, scores = {}, []
    for name, reqs in sorted(groups.items()):
        cnt = counts[name]
        met, size = sum(reqs.values()), len(reqs)
        score = Fraction(100 * met, size)
        scores.append(score)
        parts[name] = {"met": met, "requirements": size, "score": float(score),
                       "passed": cnt["PASS"], "failed": cnt["FAIL"],
                       "missing": cnt["NOT_RUN"], "cases": cnt.total()}
    mean, floor = sum(scores) / len(scores), min(scores)
    # The numerical threshold alone can never clear an observed failure.
    threshold = mean >= 95 and floor >= 90
    ok = threshold and all(r["status"] == "PASS" for r in details)
    return {"verdict": "PASS" if ok else "HOLD", "parts": parts, "mean": float(mean),
            "minimum": float(floor), "threshold_met": threshold,
            "counts": {s: sum(r["status"] == s for r in details)
                       for s in ("PASS", "FAIL", "NOT_RUN")}}


def combine(past, latest):
    """Append one batch without silently accepting changed plans or synthetic/local mixing."""
    for batch in (past, latest):
        keys(batch, ["schema", "project", "plan_id", "source", "runs"])
        require(type(batch["runs"]) is list and batch["runs"], "empty batch")
    for key in ("schema", "project", "plan_id", "source"):
        require(canonical(past[key]) == canonical(latest[key]), "incompatible evidence batches")
    result = {**latest, "runs": past["runs"] + latest["runs"]}
    require(len(canonical(result)) <= 16_000_000, "combined data exceeds 16 MB")
    return result


def evaluate(plan, evidence, revision):
    """A series is ordered oldest to newest, always against one plan."""
    keys(evidence, ["schema", "project", "plan_id", "source", "runs"])
    require(type(evidence["schema"]) is int and evidence["schema"] == 1, "wrong evidence schema")
    require(evidence["project"] == plan.project and evidence["plan_id"] == plan.fingerprint,
            "project/plan mismatch, regenerate jobs and collect fresh evidence")
    require(evidence["source"] in ("synthetic", "local"), "invalid evidence source")
    runs = evidence["runs"]
    require(type(runs) is list and 1 <= len(runs) <= 100, "need 1..100 runs")
    require(len(runs) * len(plan.jobs) <= 50000, "history too large")
    history, vectors, revisions = [], [], set()
    previous, ever_failed = {}, set()
    for run in runs:
        keys(run, ["revision", "observations"])
        rev = label(run["revision"])
        require(rev not in revisions, "duplicate revision")
        revisions.add(rev)
        observations = run["observations"]
        require(type(observations) is list and len(observations) <= len(plan.jobs),
                "invalid result array")
        by_id = {}
        for item in observations:
            require(type(item) is dict and type(item.get("id")) is str, "expected observation id")
            case = item["id"]
            require(case in plan.oracle and case not in by_id, "unknown or duplicate case")
            by_id[case] = item

        details = []
        for case, rule in plan.oracle.items():
            outcome = compare(rule, by_id.get(case))
            details.append({"id": case, "part": rule["part"], "requirement": rule["requirement"],
                            **outcome})
        summary = summarize(details)
        current = {d["id"]: d["status"] for d in details}
        regression = [c for c, s in current.items() if s == "FAIL" and previous.get(c) == "PASS"]
        missing = [c for c, s in current.items() if s == "NOT_RUN" and previous.get(c) == "PASS"]
        fixed = [c for c, s in current.items() if s == "PASS" and previous.get(c) == "FAIL"]
        history.append({"revision": rev, **summary, "regressions": regression,
                        "lost_evidence": missing, "fixed": fixed,
                        "recurrences": sorted(set(regression) & ever_failed)})
        ever_failed.update(c for c, s in current.items() if s == "FAIL")
        previous = current
        # Diagnostic axes use case fractions. Requirement scores stay separate.
        groups = summary["parts"]
        vectors.append(None if summary["counts"]["NOT_RUN"] else
                       [100 * p["passed"] / p["cases"] for p in groups.values()])
    require(label(revision) == history[-1]["revision"], "latest revision differs from requested revision")
    movement = trajectory(vectors, [100] * len(groups))
    issue_counts = dict(Counter(i for d in details for i in d["issues"]))
    issues = [r for r in details if r["status"] != "PASS"]
    regressed = set(regression)
    priorities = sorted(issues, key=lambda r: (r["status"] != "FAIL",
                        r["id"] not in regressed, r["id"]))
    return {"schema": 1, "project": plan.project, "source": evidence["source"],
            "plan_id": plan.fingerprint, "evidence_id": digest(evidence), "revision": revision,
            "scope": "local_only", "verdict": history[-1]["verdict"], "coverage": plan.coverage,
            "axes": list(groups), "vectors": vectors, "motion": movement, "history": history,
            "details": details, "issue_counts": issue_counts, "next_cases": [r["id"] for r in priorities]}


def event(report):
    """Allowlisted, passive export. No inputs, results, credentials or actions."""
    return {"type": "quality.review.v1", "event_id": report["evidence_id"],
            "project": report["project"], "revision": report["revision"], "scope": "local_only",
            "source": report["source"], "plan_id": report["plan_id"], "verdict": report["verdict"],
            "counts": report["history"][-1]["counts"], "movement": report["motion"]["state"],
            "regressions": len(report["history"][-1]["regressions"])}
