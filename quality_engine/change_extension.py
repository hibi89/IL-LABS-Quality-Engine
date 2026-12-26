"""Optional same-build follow-up. Prior visits affect order only, never the current verdict."""
from .change_spec import integer
from .contracts import digest, keys, label, require


def series_id(plan):
    return digest({k: v for k, v in plan.items() if k not in ("stamp", "run_id", "prior")})


def link(previous, result):
    require(result["verdict"] == "PASS" and result["mandatory_ok"] and not result["stop"] and
            all(c["state"] == "pass" for c in result["cases"]),
            "extension needs a stable passing run")
    old = previous["prior"] or dict(rounds=0, seen=[], calls=0)
    return dict(series=series_id(previous), parent=digest(result), run_id=previous["run_id"],
                rounds=old["rounds"]+1, calls=old["calls"]+result["costs"]["calls"],
                seen=sorted(set(old["seen"]) | {c["id"] for c in result["cases"]}))


def validate_prior(plan, cases, fixed, sample, price):
    prior = plan["prior"]
    if prior is None:
        return
    keys(prior, ("series", "parent", "run_id", "rounds", "calls", "seen"))
    require(not plan["replay"] and not plan["shrink"] and plan["effort"] == "strict" and
            all(not c.sequence for c in cases.values()), "extension requires strict queries only")
    require(label(prior["run_id"]) != plan["run_id"] and len(label(prior["parent"])) == 64
            and prior["series"] == series_id(plan), "extension scope changed")
    rounds = integer(prior["rounds"], 1, len(cases))
    prior_calls = integer(prior["calls"], 1, plan["budget"]*rounds)
    require(type(prior["seen"]) is list and all(type(k) is str for k in prior["seen"]),
            "invalid visit list")
    seen = set(prior["seen"])
    controls = set(fixed) | set(sample)
    require(sorted(seen) == prior["seen"] and controls <= seen < cases.keys(),
            "no unseen input or invalid visit list")
    # Strict queries share a fixed two-observation price. Prior PASS permits
    # neither partial observations nor uncertain per-case costs.
    per_case = price(plan, next(iter(cases.values())))
    require((len(seen) + len(controls)*(rounds-1))*per_case == prior_calls
            and (len(controls)+1)*per_case <= plan["budget"],
            "extension lacks space for new inputs")


def progress(plan, complete, calls):
    prior = plan["prior"]
    if prior is None:
        return None
    seen = set(prior["seen"])
    return dict(parent=prior["parent"], round=prior["rounds"]+1, previous=len(seen),
                new=len(complete - seen), visited=len(seen | complete),
                calls=prior["calls"]+calls)
