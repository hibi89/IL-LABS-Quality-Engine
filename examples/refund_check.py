"""QE-only partial return experiment. Synthetic functions, no external services or models."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import mean
from time import perf_counter_ns

from quality_engine.change_adapter import Target
from quality_engine.change_plan import make_plan, prepare, strategy
from quality_engine.change_registry import receive
from quality_engine.change_report import events
from quality_engine.change_run import run, verify
from quality_engine.change_select import search
from quality_engine.change_spec import validate_rules
from quality_engine.contracts import digest, pretty, read, require

EXPECTED = {"clean": [], "rewrite": [2, 6], "waiver": [15],
            "liability": [19, 23], "overlap": [31]}
METHODS = ("guided", "boundary", "reversed")
CAPS = (32, 48, 64)
SEED = 91000


def protocol():
    reference = read(Path(__file__).with_name("refund_reference.json"))
    require(reference["schema"] == "qe-refund-lab/1", "wrong reference")
    flow = dict(id="refund", mode="query", fields=["amount"], steps=[], initial=None, exclude=[])
    spec = dict(schema="qe-change/1", project="refund-study", tenant="sandbox",
                input_version="1", environment="isolated", source_kind="synthetic",
                axes=reference["axes"], flows=[flow], pairwise=False,
                mandatory=[f"refund.{m}" for m in reference["mandatory"]])
    oracle = dict(schema="qe-oracle/1", spec_id=digest(spec), source=reference["source"],
                  version=reference["version"], rules=[dict(id="REFUND-1", flow="refund",
                                                            field="amount", expected=reference["amounts"])])
    validate_rules(spec, oracle)
    return spec, oracle


def refund(x, build):
    # Deliberately separate implementation. This function receives no reference table.
    if not x["partial"]:
        return 10000
    eligible = x["revised"] or build == "rewrite"
    waiver = x["waived"] and not (x["remote"] and build == "waiver")
    seller = x["seller"] and build != "liability"
    exempt = (waiver or seller) and not (build == "overlap" and waiver and seller and x["remote"])
    return 4000 - (500 + 200 * x["remote"] if eligible and not exempt else 0)


def pair(build, clock):
    def endpoint(name):
        def call(job, timeout_ms):
            require(job["op"] == "query", "read only")
            value = refund(job["inputs"], name)
            clock.append(perf_counter_ns())
            return dict(amount=value)
        return Target(name, "synthetic-1", call)
    return [endpoint("reference-build"), endpoint(build)]


def exercise(out, spec, oracle, build, method, budget):
    """Each version receives both independent observations. Charge misses the full budget."""
    path = out/(method+"-"+build)
    stamps = []
    targets = pair(build, stamps)
    start = perf_counter_ns()
    report = run(spec, oracle, targets, path, seed=SEED, budget=budget, timeout_ms=120000,
                 policy="guided" if method == "all" else method)
    wall = perf_counter_ns()-start
    plan, checked = verify(path)
    require(report == checked and not report["stop"] and
            len(stamps) == budget == report["costs"]["calls"], "incomplete observations")
    require(report["verdict"] == ("HOLD" if report["counts"].get("regression") else "PASS")
            and set(report["counts"]) <= {"pass", "regression"}, "unexpected verdict")
    order = [r["mask"] for r in report["cases"]]
    failed = [r["mask"] for r in report["cases"] if r["failed"]]
    confirmed = 4*(order.index(failed[0])+1) if failed else 0
    context, batch = events(plan, report, plan["targets"][1])
    exported = read(path/"final/plans-1.json")
    require(all(row["prediction_ref"] is None for row in exported), "unexpected ML reference")
    ledger = out/"test-plan.sqlite"
    require(receive(ledger, exported, context, batch)["added"] == budget//4, "missing plan")
    require(receive(ledger, exported, context, batch)["added"] == 0, "duplicate plan")
    amounts = {r["mask"]: r["samples"][-1][0]["value"]["amount"] for r in report["cases"]}
    return dict(order=order, failed=failed, calls=budget, first=confirmed,
                elapsed_to_confirmation_ns=stamps[confirmed-1]-start if failed else None,
                wall_ns=wall, callback_ns=report["costs"]["callback_ns"],
                evidence_id=report["evidence_id"], mandatory_ok=report["mandatory_ok"]), amounts


def path_for(spec, seed, method, normal):
    """Only the neutral candidate responses are visible in this ordering phase."""
    plan = make_plan(spec, None, pair("clean", []), seed=seed, budget=128, policy=method)
    cases, mandatory, _, control = prepare(plan)
    rows = []
    def observe(case, reason):
        rows.append(case.mask)
        return "ok", (), digest(dict(amount=normal[case.mask]))
    first = {cid: observe(cases[cid], "fixed") for cid in [*mandatory, *control]}
    search(spec, cases, strategy(plan), seed, first, observe)
    require(len(rows) == len(set(rows)) == len(cases) == 32, "incomplete order")
    return rows


def orders(spec, seed, normal):
    guided = path_for(spec, seed, "guided", normal)
    boundary = path_for(spec, seed, "boundary", normal)
    n = len(spec["mandatory"])+1
    require(guided[:n] == boundary[:n], "unprotected controls")
    return dict(guided=guided, boundary=boundary, reversed=guided[:n] + guided[n:][::-1])


def first_hit(order, mismatches, cap):
    return next((4*i for i, mask in enumerate(order[:cap//4], 1) if mask in mismatches), 0)


def study(out, repetitions=150):
    require(1 <= repetitions <= 150, "invalid repetitions")
    out = Path(out)
    out.mkdir(exist_ok=False, parents=True)
    spec, oracle = protocol()
    truth, runs, live = {}, {}, {}
    for build, masks in EXPECTED.items():
        result, amounts = exercise(out, spec, oracle, build, "all", 128)
        require(sorted(result["failed"]) == masks, "mismatch with prespecified truth")
        truth[build] = result["failed"]
        runs[build] = result
        if build == "clean":
            normal = amounts
    for method in METHODS[:2]:
        live[method] = {}
        for build in EXPECTED:
            result, _ = exercise(out, spec, oracle, build, method, 32)
            require(result["failed"] == [m for m in result["order"] if m in truth[build]],
                    "order changed verdict")
            live[method][build] = result
        print(method, "direct control and mutations verified", flush=True)
    traces = []
    for seed in range(SEED, SEED+repetitions):
        paths = orders(spec, seed, normal)
        if seed == SEED:
            for method in live:
                for build, result in live[method].items():
                    hit = first_hit(paths[method], truth[build], 32)
                    k = (hit or 32)//4
                    require(hit == result["first"] and result["order"][:k] == paths[method][:k],
                            "selection prefix differs")
        traces.append(dict(seed=seed, paths=paths))
    aggregate = {}
    for cap in CAPS:
        table = {}
        for method in METHODS:
            defects = [b for b in truth if b != "clean"]
            found = {build: [first_hit(t["paths"][method], truth[build], cap) for t in traces]
                     for build in defects}
            counts = {build: sum(bool(c) for c in calls) for build, calls in found.items()}
            require(counts["rewrite"] == repetitions, "mandatory defect missed")
            total = sum(counts.values())
            table[method] = dict(hits_by_cause=counts, mean_distinct=round(total/repetitions, 4),
                                 misses=4*repetitions-total,
                                 mean_capped_calls=round(mean(n or cap for seq in found.values()
                                                              for n in seq), 4))
        aggregate[str(cap)] = table
    summary = dict(ml="NOT_RUN", independent_acceptance="NOT_RUN", iterations=repetitions,
                   source="synthetic", engine=read(out/"all-clean/plan.json")["engine"],
                   reference=digest(oracle), totals=aggregate, census=runs, direct=live)
    (out/"paths.json").write_text(pretty(traces), encoding="utf8")
    (out/"summary.json").write_text(pretty(summary), encoding="utf8")
    return summary


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=150)
    args = parser.parse_args()
    print(pretty(study(args.out, args.repeats)["totals"]))
