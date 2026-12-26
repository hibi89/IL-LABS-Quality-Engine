"""Compare observations with a pinned, separate oracle. No approval or release authority."""
from .change_spec import expected
from .contracts import canonical


def clean_screen(case, flow, samples, rules):
    """Repeat anything except a fully specified, identical, single clean response."""
    answers = expected(rules, case)
    if {r["field"] for r in answers.values()} != set(flow["fields"]):
        return False
    reference = {r["field"]: r["value"] for r in answers.values()}
    return all(len(group) == 1 and group[0]["status"] == "ok"
               and canonical(reference) == canonical(group[0]["value"]) for group in samples)


def judge(case, flow, samples, rules, approved, *, single=False):
    answers = expected(rules, case)
    bound = {entry["field"] for entry in answers.values()}
    missing = sorted(set(flow["fields"]) - bound)
    values = []
    failures = []
    evidence = []
    for trials in samples:
        successful = [s["value"] for s in trials if s["status"] == "ok"]
        status = ("sampled" if single else "unknown" if len(successful) < 2 else
                  "flaky" if canonical(successful[0]) != canonical(successful[1]) else "stable")
        evidence.append(status)
        value = successful[0] if status == "stable" else None
        values.append(value)
        failures.append(sorted(
            key for key, rule in answers.items()
            if value is not None and canonical(rule["value"]) != canonical(value[rule["field"]])
        ))
    before = failures[0] if len(failures) == 2 else []
    after = failures[-1]
    changed = len(values) == 2 and canonical(values[0]) != canonical(values[-1])
    recurring = sorted(set(approved) & set(after))
    if single:
        state = "sampled"
    elif values[-1] is None:
        state = evidence[-1]
    elif recurring:
        state = "recurrence"
    elif after:
        if len(values) == 1 or values[0] is None:
            state = "violation"
        elif set(after) - set(before):
            state = "regression"
        else:
            state = "existing"
    elif values[0] is None:
        state = evidence[0]
    elif missing:
        state = "review" if changed else "unknown"
    elif before:
        state = "fixed"
    else:
        state = "pass"
    return dict(state=state, stability=evidence, expected=answers, missing=missing, before_failed=before,
                failed=after, recurring=recurring, samples=samples)


def summarize(rows, pending, stopped):
    mandatory_ok = not pending and all(
        r["state"] in ("pass", "fixed") for r in rows if r["mandatory"])
    for row in rows:
        if row["state"] == "fixed" and not mandatory_ok:
            row["state"] = "repair_pending"
    if any(r["failed"] for r in rows):
        verdict = "HOLD"
    elif not mandatory_ok or stopped or not rows or any(
            r["state"] not in ("pass", "fixed", "sampled") for r in rows):
        verdict = "INCOMPLETE"
    else:
        verdict = "PASS"
    return verdict, mandatory_ok
