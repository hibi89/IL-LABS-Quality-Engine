"""Bind a certified proposal to a V3 run. No extra calls beyond the frozen suite."""
from hashlib import sha256
from pathlib import Path

from ..change_plan import make_plan, preview, scope_id
from ..change_select import independent
from ..change_registry import reviews
from ..change_run import run as execute_v3, verify as verify_v3
from ..change_spec import expected, validate, validate_rules
from ..contracts import canonical, digest, keys, label, read, require
from .audit import audit, observations


def version():
    return digest({f.name: sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                   for f in Path(__file__).parent.glob("*.py")})


def _bind(request, proposal, spec, oracle):
    audit(request, proposal)
    require(proposal["state"] == "READY", "unfunded route plan")
    cases = validate(spec)
    validate_rules(spec, oracle)
    require(len(spec["flows"]) == 1 and spec["flows"][0]["id"] == request["flow"]
            and spec["project"] == request["project"] and spec["axes"] == request["axes"],
            "wrong project or flow")
    routes = request["routes"]
    require({c.mask for c in cases.values()} == {m for m, r in enumerate(routes) if r is not None},
            "different feasible space")
    fields = set(spec["flows"][0]["fields"])
    require("route" in fields and len(fields) > 1, "route and outcome fields required")
    for case in cases.values():
        answers = {rule["field"]: rule["value"] for rule in expected(oracle, case).values()}
        require(set(answers) == fields and canonical(answers["route"]) == canonical(routes[case.mask]),
                "incomplete or incompatible rules")
    controls = [f"{request['flow']}.{m}" for m in request["fixed"]]
    if "catalog" in request:
        require(any(r["field"] == "route" and r["id"] == "profile-" + request["catalog"][:32]
                    for r in oracle["rules"]), "different catalog")
        sample = independent(cases, spec["mandatory"], 1, 0)
        require(set(sample + spec["mandatory"]) <= set(controls), "missing controls")
    else:
        sample = independent(cases, set(spec["mandatory"] + controls), 1, 0)
    probes = [f"{request['flow']}.{m}" for m in proposal["probes"]]
    return list(dict.fromkeys(controls + sample + probes)), sample


def _binding(request, proposal, plan):
    return digest([version(), request, proposal, scope_id(plan)])


def preflight(request, proposal, spec, oracle, targets, *, calls, bank=None, timeout_ms=30000):
    """Get a stable scope for a fixed budget, adapters, independent oracle and review bank."""
    ids, sample = _bind(request, proposal, spec, oracle)
    targets = tuple(targets)
    if "catalog" in request:
        for target in targets:
            require(target.transport == "recording" or
                    label(target.version).startswith(request["catalog"] + "-"), "different adapter catalog")
    plan = make_plan(spec, oracle, targets, budget=calls, timeout_ms=timeout_ms,
                     independent_count=0, reviews=reviews(bank, spec, oracle), replay=ids)
    info = preview(plan)
    return dict(scope=_binding(request, proposal, plan), v3_scope=scope_id(plan),
                calls=info["mandatory_calls"], fits=info["fits"], fixed=list(info["mandatory"]),
                independent=sample, cases=len(info["mandatory"]))


def _result(request, proposal, scope, result):
    evidence = observations(request, proposal, result)
    status = result["verdict"]
    if status == "PASS" and any(evidence[k] for k in
                                ("missing_routes", "missing_pairs", "missing_fixed", "unknown", "drift")):
        status = "INCOMPLETE"
    return dict(schema="qe-route-result/1", scope=scope, verdict=status,
                run=result["run_id"], proof=digest(result), calls=result["costs"]["calls"],
                coverage=evidence, release="NOT_AUTHORIZED")


def _write(path, value):
    with path.open("xb") as f:
        f.write(canonical(value))


def run(request, proposal, spec, oracle, targets, folder, *, expect_scope, calls,
        bank=None, timeout_ms=30000):
    """Trusted local adapters and offline recordings. The V3 bank and controls stay mandatory."""
    targets = tuple(targets)
    checked = preflight(request, proposal, spec, oracle, targets, calls=calls, bank=bank,
                        timeout_ms=timeout_ms)
    require(checked["fits"] and checked["scope"] == expect_scope, "preflight mismatch")
    root = Path(folder)
    root.mkdir(exist_ok=False, parents=True)
    _write(root/"routes.json", dict(request=request, proposal=proposal, scope=expect_scope))
    ids, _ = _bind(request, proposal, spec, oracle)
    result = execute_v3(spec, oracle, targets, root/"run", bank=bank,
                        expect_scope=checked["v3_scope"], budget=calls,
                        timeout_ms=timeout_ms, independent_count=0, replay=ids)
    report = _result(request, proposal, expect_scope, result)
    _write(root/"result.json", report)
    return report


def verify(folder, *, expect_scope):
    """Compare with a separately retained preflight identity; never call an adapter."""
    root = Path(folder)
    require(root.is_dir() and not root.is_symlink(), "invalid folder")
    for name in ("routes.json", "result.json"):
        path = root/name
        require(path.is_file() and not path.is_symlink(), "missing or redirected artifact")
    raw = read(root/"routes.json")
    keys(raw, ("request", "proposal", "scope"))
    require((root/"routes.json").read_bytes() == canonical(raw) and raw["scope"] == expect_scope,
            "wrong route evidence")
    req, offer = raw["request"], raw["proposal"]
    plan, evidence = verify_v3(root/"run")
    require(_binding(req, offer, plan) == expect_scope, "different scope")
    ids, _ = _bind(req, offer, plan["spec"], plan["oracle"])
    require(plan["replay"] == ids and plan["effort"] == "strict"
            and plan["independent_count"] == 0 and plan["prior"] is None
            and plan["shrink"] == 0 and preview(plan)["fits"], "nonconforming execution")
    report = _result(req, offer, expect_scope, evidence)
    require((root/"result.json").read_bytes() == canonical(report), "report changed")
    return report
