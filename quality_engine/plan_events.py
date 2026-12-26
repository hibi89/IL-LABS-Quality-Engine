"""Optional offline QE test_plan profile. No model, execution or release authority."""
from datetime import datetime, timezone

from .contracts import canonical, keys, label, require

COMMON = ("schema_version", "event_id", "run_id", "case_id", "tenant_alias",
          "observed_at", "source_kind", "input_version", "policy_version", "build_ref")
PLAN = ("engine_version", "plan_version", "seed", "budget", "selection_reason",
        "mandatory", "prediction_ref")
CONTEXT = ("run_id", "tenant_alias", "source_kind", "input_version", "policy_version",
           "build_ref", "engine_version", "plan_version", "seed")


def check_plan(record):
    keys(record, COMMON + PLAN + ("kind",))
    require(record["schema_version"] == "1" and record["kind"] == "test_plan",
            "unsupported profile")
    for field in ("event_id", "case_id", *CONTEXT[:-1]):
        label(record[field])
    require(record["source_kind"] in ("synthetic", "observed"), "invalid source")
    stamp = record["observed_at"]
    require(type(stamp) is str and len(stamp) == 20 and stamp.isascii(), "UTC required")
    instant = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    require(instant.isoformat().replace("+00:00", "Z") == stamp, "UTC required")
    for field, minimum in (("seed", 0), ("budget", 1)):
        require(type(record[field]) is int and minimum <= record[field] < 2**53,
                "invalid seed or call budget")
    require(type(record["mandatory"]) is bool, "invalid mandatory flag")
    allowed = ("fixed",) if record["mandatory"] else ("independent", "boundary", "qe")
    require(record["selection_reason"] in allowed, "invalid selection reason")
    require(record["prediction_ref"] is None, "standalone plans only")


def accept_batch(records, context):
    """Validate one complete run against trusted local context before releasing any rows."""
    keys(context, CONTEXT)
    events, cases = {}, set()
    for record in records:
        check_plan(record)
        require(canonical({k: record[k] for k in CONTEXT}) == canonical(context),
                "foreign run or version")
        event = record["event_id"]
        if event in events:
            require(events[event] == record, "conflicting event")
            continue
        require(record["case_id"] not in cases, "case repeated under new event")
        cases.add(record["case_id"])
        events[event] = record.copy()
    require(events, "empty batch")
    return list(events.values())


def test_plan(context, *, event_id, case_id, observed_at, budget, reason):
    keys(context, CONTEXT)
    record = dict(context, schema_version="1", kind="test_plan", event_id=event_id,
                  case_id=case_id, observed_at=observed_at, budget=budget,
                  selection_reason=reason, mandatory=reason == "fixed", prediction_ref=None)
    check_plan(record)
    return record
