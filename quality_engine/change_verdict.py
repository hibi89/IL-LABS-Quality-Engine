"""Compare observations with a pinned, separate oracle. No approval or release authority."""
from .change_spec import expected
from .contracts import canonical


def judge(case, flow, samples, rules, approved):
    answers = expected(rules, case)
    bound = {entry["field"] for entry in answers.values()}
    missing = sorted(set(flow["fields"]) - bound)
    values = []
    failures = []
    unstable = False
    for trials in samples:
        successful = [s["value"] for s in trials if s["status"] == "ok"]
        if len(successful) == 2 and canonical(successful[0]) != canonical(successful[1]):
            unstable = True
        value = successful[0] if len(successful) == 2 else None
        values.append(value)
        failures.append(sorted(
            key for key, rule in answers.items()
            if value is not None and canonical(rule["value"]) != canonical(value[rule["field"]])
        ))
    before = failures[0] if len(failures) == 2 else []
    after = failures[-1]
    changed = len(values) == 2 and canonical(values[0]) != canonical(values[-1])
    recurring = sorted(set(approved) & set(after))
    if unstable:
        state = "flaky"
    elif None in values:
        state = "unknown"
    elif recurring:
        state = "recurrence"
    elif after:
        if len(values) == 1:
            state = "violation"
        elif set(after) - set(before):
            state = "regression"
        else:
            state = "existing"
    elif missing:
        state = "review" if changed else "unknown"
    elif before:
        state = "fixed"
    else:
        state = "pass"
    if state in ("unknown", "flaky"):
        before, after, recurring = [], [], []
    return dict(state=state, expected=answers, missing=missing, before_failed=before,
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
            r["state"] not in ("pass", "fixed") for r in rows):
        verdict = "INCOMPLETE"
    else:
        verdict = "PASS"
    return verdict, mandatory_ok
