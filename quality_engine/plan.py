"""Build a reproducible case list and a separate oracle from a frozen contract."""
from copy import deepcopy
from dataclasses import dataclass
from itertools import permutations

from .contracts import canonical, digest, keys, label, number, require
from .matrix import matrix
from .reasons import compile_policy


@dataclass(frozen=True)
class Plan:
    project: str
    fingerprint: str
    jobs: list
    oracle: dict
    coverage: dict

    def request(self):
        return {"schema": 1, "project": self.project, "plan_id": self.fingerprint,
                "coverage": self.coverage.copy(), "jobs": deepcopy(self.jobs)}


def ledger_cases(spec):
    keys(spec, ["lots", "replay", "return_units"])
    lots = spec["lots"]
    require(type(lots) is dict and 2 <= len(lots) <= 5, "use 2..5 distinct event IDs")
    replay = label(spec["replay"])
    require(replay in lots, "unknown replay event")
    for event, qty in lots.items():
        require(label(event) not in ("RETURN", "TWIN"), "reserved event ID")
        require(type(qty) is int and 0 < qty <= 10**9, "positive integer units required")
    total = sum(lots.values())
    refund = spec["return_units"]
    require(type(refund) is int and 0 < refund <= total, "return exceeds total")
    base = sorted(lots)
    events = [{"id": name, "units": lots[name]} for name in base]

    def result(value):
        return {"state": "ok", "net": value}

    yield "total", events, result(total)
    for order in sorted(set(permutations(base + [replay]))):
        sequence = [{"id": name, "units": lots[name]} for name in order]
        yield "replay", sequence, result(total)
    yield "return", events + [{"id": "RETURN", "units": -refund}], result(total - refund)
    yield "same_units", events + [{"id": "TWIN", "units": lots[replay]}], result(total + lots[replay])
    yield "conflict", events + [{"id": replay, "units": lots[replay] + 1}], {
        "state": "conflict", "net": None}


def build(spec):
    spec = deepcopy(spec)
    keys(spec, ["schema", "project"], ["ledger", "checks", "matrix", "scenes"])
    require(type(spec["schema"]) is int and spec["schema"] == 1, "expected schema 1")
    project = label(spec["project"])
    jobs, oracle, summary = [], {}, {}
    expanded = 0
    requirements = set()
    counts = {}

    def add(req, part, data, answer, bands=None, reasons=None):
        nonlocal expanded
        counts[req] = counts.get(req, 0) + 1
        case = f"{req}/{counts[req]:04d}"
        require(len(jobs) < 4096, "case limit exceeded")
        jobs.append({"id": case, "input": data})
        oracle[case] = {"requirement": req, "part": part, "expect": answer, "bands": bands}
        if reasons is not None:
            oracle[case]["reasons"] = reasons
        expanded += len(canonical(jobs[-1])) + len(canonical(oracle[case]))
        require(expanded <= 8_000_000, "expanded plan exceeds 8 MB")

    if "ledger" in spec:
        for kind, events, answer in ledger_cases(spec["ledger"]):
            add("ledger." + kind, "ledger", {"events": events}, answer)

    checks = spec.get("checks", [])
    scenes = spec.get("scenes", [])
    require(type(checks) is list and type(scenes) is list, "checks and scenes must be arrays")
    for check in checks:
        keys(check, ["id", "part", "cases"])
        key = "check." + label(check["id"])
        part = label(check["part"])
        require(part not in ("ledger", "ui"), "reserved part")
        require(key not in requirements, "duplicate requirement")
        requirements.add(key)
        require(type(check["cases"]) is list and check["cases"], "empty check")
        for item in check["cases"]:
            keys(item, ["input", "expect"], ["reasons"])
            reasons = None
            if "reasons" in item:
                label(item["expect"])
                reasons = compile_policy(item["reasons"])
            add(key, part, item["input"], item["expect"], reasons=reasons)

    rows = [{}]
    if "matrix" in spec:
        require(scenes, "matrix needs scenes")
        grid = spec["matrix"]
        keys(grid, ["factors", "mode"], ["pinned", "stride"])
        rows, summary = matrix(grid["factors"], grid.get("pinned", []),
                               grid["mode"], grid.get("stride", 1))
    for scene in scenes:
        keys(scene, ["id", "input", "facts", "bands"])
        key = "scene." + label(scene["id"])
        require(key not in requirements, "duplicate scene")
        requirements.add(key)
        facts, bands = scene["facts"], scene["bands"]
        require(type(facts) is dict and facts and type(bands) is dict and 1 <= len(bands) <= 64,
                "scene needs facts and 1..64 measurements")
        for name, limits in bands.items():
            label(name)
            require(type(limits) is list and len(limits) == 2, "band = [target, tolerance]")
            number(limits[0], 0.000001)
            number(limits[1])
        for row in rows:
            add(key, "ui", {"scene": scene["input"], "environment": row}, facts, bands)

    require(jobs, "empty plan")
    fingerprint = digest({"spec": spec, "jobs": jobs, "oracle": oracle})
    return Plan(project, fingerprint, jobs, oracle, summary)
