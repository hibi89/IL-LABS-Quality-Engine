"""QE-W01: known four-way triggers and deliberately misspecified controls."""
from itertools import combinations, product
from pathlib import Path

from quality_engine.adapter import capture
from quality_engine.contracts import pretty, read
from quality_engine.evaluate import evaluate
from quality_engine.matrix import matrix
from quality_engine.plan import build
from quality_engine.witness import replay_spec, solve


def pin(values):
    return [{"id": k, "terms": {k: 1}, "min": v, "max": v} for k, v in values.items()]


def study():
    names = list("abcdefgh")
    baseline, _ = matrix({k: ["0", "1"] for k in names}, [], "pairwise", 1)
    rows = [{k: int(v) for k, v in row.items()} for row in baseline]
    totals = {"pairwise": 0, "target": 0, "wrong": 0}
    calls = totals.copy()
    nodes = {"target": 0, "wrong": 0}
    false_alarms = totals.copy()
    trials = 0

    def measure(method, candidates, trigger):
        # A synthetic service drops a record iff all four flags match.
        def broken(x):
            return 0 if all(x[k] == v for k, v in trigger.items()) else 1

        def fixed(x):
            return 1

        calls[method] += len(candidates)
        totals[method] += any([broken(x) != 1 for x in candidates])
        false_alarms[method] += any([fixed(x) != 1 for x in candidates])

    for axes in combinations(names, 4):
        for bits in product((0, 1), repeat=4):
            trials += 1
            trigger = dict(zip(axes, bits))
            measure("pairwise", rows, trigger)
            for method in nodes:
                hypothesis = trigger.copy()
                if method == "wrong":
                    hypothesis[axes[0]] ^= 1
                result = solve({"schema": "witness/1", "id": "flags", "variables": names,
                                "rules": pin(hypothesis)})
                nodes[method] += result["search_nodes"]
                measure(method, result["witnesses"], trigger)
    return {"trials": trials, "detected": totals, "false_alarms": false_alarms,
            "calls_per_build": calls, "model_nodes": nodes}


def replay():
    model = read(Path(__file__).with_name("witness_orders.json"))
    result = solve(model)
    # Separate fixture oracle: the two permitted invoice allocations.
    def expected(point):
        return {k for k in point if point[k]} in ({"A", "B"}, {"C", "D"})

    def first_only(p):
        return bool(p["A"] and p["B"])

    def repaired(p):
        return 60*p["A"] + 40*p["B"] + 70*p["C"] + 30*p["D"] == 100

    plan = build(replay_spec(model, result, expected))
    request = plan.request()
    evidence = {"schema": 1, "project": plan.project, "plan_id": plan.fingerprint,
                "source": "synthetic", "runs": [capture(request, "first", first_only),
                                                capture(request, "both", repaired)]}
    return evaluate(plan, evidence, "both")


if __name__ == "__main__":
    report = replay()
    print(pretty({"synthetic": study(), "replay": [h["counts"] for h in report["history"]]}))
