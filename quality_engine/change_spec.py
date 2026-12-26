"""Declarative, finite change checks. Only identifiers, switches and bounded measurements."""
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from .contracts import canonical, decode_json, digest, keys, label, require


def copy_json(value):
    return decode_json(canonical(value))


def integer(value, low, high):
    require(type(value) is int and low <= value <= high, "integer outside supported range")
    return value


def names(values, low, high):
    require(type(values) is list and low <= len(values) <= high, "wrong list size")
    for name in values:
        label(name)
        require(len(name) <= 40, "use short aliases")
    require(len(set(values)) == len(values), "duplicate label")
    return values


def scalar(value):
    if type(value) is not bool:
        integer(value, -(2**53 - 1), 2**53 - 1)
    return value


def snapshot(value):
    require(type(value) is dict and 1 <= len(value) <= 16, "expected a small state snapshot")
    names(list(value), 1, 16)
    for v in value.values():
        scalar(v)


@dataclass(frozen=True)
class Case:
    flow: str
    mask: int
    steps: tuple
    sequence: bool

    @property
    def id(self):
        return f"{self.flow}.{self.mask}"

    @property
    def cost(self):
        return 2 + len(self.steps) if self.sequence else 1


def validate(spec):
    keys(spec, ("schema", "project", "tenant", "input_version", "environment", "source_kind",
                "axes", "flows", "mandatory", "pairwise"))
    require(spec["schema"] == "qe-change/1", "unsupported project schema")
    for field in ("project", "tenant", "input_version", "environment"):
        label(spec[field])
    require(spec["source_kind"] in ("synthetic", "observed"), "invalid source")
    require(type(spec["pairwise"]) is bool, "pairwise must be boolean")
    axes = names(spec["axes"], 2, 8)
    flows = spec["flows"]
    require(type(flows) is list and 1 <= len(flows) <= 8, "expected 1..8 flows")
    cases = {}
    for flow in flows:
        keys(flow, ("id", "mode", "fields", "steps", "initial", "exclude"), ("emphasis",))
        require(len(label(flow["id"])) <= 40, "use short flow aliases")
        names(flow["fields"], 1, 16)
        require(flow["mode"] in ("query", "sequence"), "unsupported flow")
        seq = flow["mode"] == "sequence"
        if "emphasis" in flow:
            require(not seq and len(axes) >= 5 and flow["emphasis"] in
                    ("neutral", "enabled", "disabled"), "emphasis requires a 5..8 switch query")
        steps = flow["steps"]
        require(type(steps) is list and len(steps) <= 12, "invalid action list")
        if seq:
            snapshot(flow["initial"])
            require(steps, "a sequence needs at least one action")
        else:
            require(not steps and flow["initial"] is None, "query cannot perform actions")
        for step in steps:
            keys(step, ("action",), ("when",))
            label(step["action"])
            if "when" in step:
                require(step["when"] in axes, "unknown action switch")
        size = 1 << len(axes)
        omit = flow["exclude"]
        require(type(omit) is list and len(omit) < size, "no feasible inputs")
        for mask in omit:
            integer(mask, 0, size - 1)
        require(len(set(omit)) == len(omit), "duplicate exclusion")
        for mask in range(size):
            if mask in omit:
                continue
            actions = tuple(s["action"] for s in steps
                            if "when" not in s or mask & (1 << axes.index(s["when"])))
            case = Case(flow["id"], mask, actions, seq)
            require(case.id not in cases, "duplicate flow")
            cases[case.id] = case
    names([f["id"] for f in flows], 1, 8)
    fixed = spec["mandatory"]
    require(type(fixed) is list and all(type(c) is str and c in cases for c in fixed)
            and len(set(fixed)) == len(fixed), "invalid mandatory list")
    return cases


def validate_rules(spec, rules):
    """Expected values reside in the verifier, never in selector or adapter arguments."""
    if rules is None:
        return
    keys(rules, ("schema", "spec_id", "version", "source", "rules"))
    require(rules["schema"] == "qe-oracle/1" and rules["spec_id"] == digest(spec),
            "wrong oracle or input version")
    for k in ("version", "source"):
        label(rules[k])
    fields = {flow["id"]: flow["fields"] for flow in spec["flows"]}
    entries = rules["rules"]
    require(type(entries) is list and 1 <= len(entries) <= 128, "invalid rules")
    used = set()
    for rule in entries:
        keys(rule, ("id", "flow", "field", "expected"))
        label(rule["id"])
        flow, field = label(rule["flow"]), label(rule["field"])
        require(field in fields.get(flow, ()) and (flow, field) not in used,
                "duplicate or unknown rule target")
        used.add((flow, field))
        values = rule["expected"]
        if type(values) is list:
            require(len(values) == 1 << len(spec["axes"]), "incomplete expected table")
            for value in values:
                if value is not None:
                    scalar(value)
        else:
            scalar(values)
    names([rule["id"] for rule in entries], 1, 128)


def expected(rules, case):
    answers = {}
    for rule in (rules or {}).get("rules", ()):
        if rule["flow"] == case.flow:
            value = rule["expected"]
            if type(value) is list:
                value = value[case.mask]
            if value is not None:
                answers[rule["id"]] = dict(field=rule["field"], value=value)
    return answers


def values(spec, case):
    return {axis: bool(case.mask & (1 << i)) for i, axis in enumerate(spec["axes"])}


def pairs(mask, dimension):
    return frozenset((a, b, (mask >> a) & 1, (mask >> b) & 1)
                     for a, b in combinations(range(dimension), 2))


def anchors(spec, cases, pinned):
    """Protect explicit tests, approved regressions and all feasible pairs if requested."""
    fixed = dict.fromkeys(spec["mandatory"], "mandatory")
    for cid in pinned:
        require(cid in cases, "approved case no longer available")
        fixed[cid] = "approved"
    if spec["pairwise"]:
        for f in spec["flows"]:
            cover = {c.id: pairs(c.mask, len(spec["axes"])) for c in cases.values()
                     if c.flow == f["id"]}
            missing = set().union(*cover.values())
            for cid in fixed:
                missing.difference_update(cover.get(cid, ()))
            while missing:
                cid = max(cover, key=lambda k: len(cover[k] & missing))
                fixed[cid] = "pairs"
                missing.difference_update(cover[cid])
    return fixed


def coverage(spec, cases, complete):
    by_flow = {}
    for f in spec["flows"]:
        pool = [c for c in cases.values() if c.flow == f["id"]]
        tested = [c for c in pool if c.id in complete]

        def count(items):
            return len(set().union(*(pairs(c.mask, len(spec["axes"])) for c in items)))
        by_flow[f["id"]] = dict(feasible=len(pool), observed=len(tested),
                                pairs=count(tested), possible_pairs=count(pool))
    return by_flow


def engine_version():
    # Source identity survives a checkout with a different line ending convention.
    from hashlib import sha256
    return digest({p.name: sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                   for p in Path(__file__).parent.glob("*.py")})
