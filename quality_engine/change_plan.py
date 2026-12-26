"""Construct a bound plan, including protected cases, before any target call."""
from datetime import datetime, timezone
from uuid import uuid4

from .change_extension import link, validate_prior
from .change_registry import check_reviews
from .change_select import POLICIES, independent
from .change_spec import anchors, copy_json, engine_version, expected, integer, validate, validate_rules
from .contracts import digest, keys, label, require


def make_plan(spec, oracle, targets, *, budget=100, timeout_ms=30000, policy="guided",
              seed=0, independent_count=1, shrink=0, reviews=(), replay=(), effort="strict",
              run_id=None, stamp=None, extend=None):
    plan = copy_json(dict(schema="qe-run/1", engine=engine_version(), spec=spec, oracle=oracle,
                          targets=[t.identity() for t in targets], budget=budget,
                          timeout_ms=timeout_ms, policy=policy, seed=seed, shrink=shrink, effort=effort,
                          independent_count=independent_count, reviews=list(reviews),
                          replay=list(replay), run_id=run_id or uuid4().hex, prior=None,
                          stamp=stamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
    if extend is not None:
        from .change_run import verify
        plan["prior"] = link(*verify(extend))
    prepare(plan)
    return plan


def scope_id(plan):
    """Repeatable preflight identity. Journal identity also includes run ID and time."""
    return digest({k: v for k, v in plan.items() if k not in ("run_id", "stamp")})


def price(plan, case):
    return 2 * sum(case.cost + (t["transport"] == "loopback") for t in plan["targets"])


def strategy(plan):
    if plan["policy"] != "guided":
        return plan["policy"]
    flows = plan["spec"]["flows"]
    if any(f["mode"] == "sequence" or f.get("emphasis", "neutral") != "neutral" for f in flows):
        return "explore"
    return "auto"


def prepare(plan):
    keys(plan, ("schema", "engine", "spec", "oracle", "targets", "budget", "timeout_ms",
                "policy", "seed", "independent_count", "shrink", "reviews", "replay",
                "run_id", "stamp", "effort", "prior"))
    require(plan["schema"] == "qe-run/1" and plan["engine"] == engine_version(),
            "unsupported plan or different engine")
    label(plan["run_id"])
    require(type(plan["stamp"]) is str and len(plan["stamp"]) == 20, "invalid timestamp")
    datetime.strptime(plan["stamp"], "%Y-%m-%dT%H:%M:%SZ")
    integer(plan["budget"], 1, 8192)
    integer(plan["timeout_ms"], 1, 86_400_000)
    integer(plan["seed"], 0, 2**32-1)
    integer(plan["independent_count"], 0, 2048)
    integer(plan["shrink"], 0, plan["budget"])
    require(plan["policy"] in (*POLICIES, "guided"), "unsupported selection policy")
    require(plan["effort"] in ("strict", "triage"), "unknown confirmation mode")
    targets = plan["targets"]
    require(type(targets) is list and 1 <= len(targets) <= 2, "one or two builds required")
    for t in targets:
        keys(t, ("build", "version", "transport"), ("port",))
        label(t["build"])
        label(t["version"])
        require(t["transport"] in ("local", "loopback", "recording"), "unsupported transport")
        if t["transport"] == "loopback":
            integer(t.get("port"), 1024, 65535)
        else:
            require("port" not in t, "port reserved for loopback")
    require(len({t["build"] for t in targets}) == len(targets), "same build twice")
    spec, oracle = plan["spec"], plan["oracle"]
    cases = validate(spec)
    validate_rules(spec, oracle)
    approvals = check_reviews(spec, oracle, plan["reviews"])
    pins = {}
    for row in approvals:
        cid = row["case_id"]
        require(cid in cases and set(row["rules"]) <= expected(oracle, cases[cid]).keys(),
                "unbound approved check")
        pins.setdefault(cid, set()).update(row["rules"])
    fixed = anchors(spec, cases, pins)
    replay = plan["replay"]
    require(type(replay) is list and all(type(cid) is str and cid in cases for cid in replay)
            and len(set(replay)) == len(replay), "invalid replay cases")
    for cid in replay:
        fixed.setdefault(cid, "replay")
    sample = [] if replay else independent(cases, fixed, plan["independent_count"], plan["seed"])
    validate_prior(plan, cases, fixed, sample, price)
    return cases, fixed, pins, sample


def preview(plan):
    cases, fixed, _, sample = prepare(plan)
    minimum = sum(price(plan, cases[cid]) for cid in fixed)
    protected = sum(price(plan, cases[cid]) for cid in sample)
    fields = {f["id"]: set(f["fields"]) for f in plan["spec"]["flows"]}
    missing = {}
    for cid, case in cases.items():
        bound = {a["field"] for a in expected(plan["oracle"], case).values()}
        gap = fields[case.flow] - bound
        if gap:
            missing[cid] = sorted(gap)
    seen = len((plan["prior"] or {}).get("seen", ()))
    return dict(scope_id=scope_id(plan), candidates=len(cases), mandatory=fixed, previously_seen=seen,
                strategy=strategy(plan), effort=plan["effort"],
                mandatory_calls=minimum, independent=sample, independent_calls=protected,
                budget=plan["budget"], timeout_ms=plan["timeout_ms"],
                fits=minimum+protected <= plan["budget"], no_oracle=missing,
                target_builds=[t["build"] for t in plan["targets"]],
                costs={cid: price(plan, case) for cid, case in cases.items()})
