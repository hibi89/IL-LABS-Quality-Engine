"""Matched budgets for follow-up coverage and opposite single-point concentrations."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import mean

from .change_study import project
from .refund_check import CAPS, METHODS, SEED as REFUND_SEED
from quality_engine.change_adapter import Target
from quality_engine.change_history import write_history
from quality_engine.change_run import run, verify
from quality_engine.contracts import digest, pretty, read, require


def regions(traces):
    """Use the already frozen normal selection prefixes. No response differs before a hit."""
    require([t["seed"] for t in traces] == list(range(REFUND_SEED, REFUND_SEED+150)),
            "expected all registered refund seeds")
    mandatory = {0, 2, 3, 7}
    edge = {m for m in range(32) if m.bit_count() in (0, 1, 4, 5)} - mandatory
    groups = dict(edge=edge, interior=set(range(32)) - mandatory - edge)
    report = {}
    for kind, pool in groups.items():
        out = dict(points=len(pool), results={})
        for cap in CAPS:
            scores = {}
            for method in METHODS:
                exposures = []
                for trace in traces:
                    path = trace["paths"][method]
                    require(sorted(path) == list(range(32)) and set(path[:4]) == mandatory
                            and trace["paths"]["guided"][:5] == path[:5], "incomplete order")
                    prefix = set(path[:cap//4])
                    exposures.append(sum(mask in prefix for mask in pool))
                scores[method] = round(mean(exposures)*100/len(pool), 3)
            out["results"][str(cap)] = scores
        report[kind] = out
    return report


def compare(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    spec = project("auto")
    oracle = dict(schema="qe-oracle/1", spec_id=digest(spec), version="1", source="constant",
                  rules=[dict(id="R", flow="probe", field="code", expected=0)])
    seed = 92000

    def probe(name, *, number=seed, prior=None, budget=32, fault=None):
        def respond(job, timeout):
            return dict(code=int(job["case"] == fault))
        path = out/name
        target = Target("snapshot", "fixed", respond)
        result = run(spec, oracle, [target], path, extend=prior, policy="auto", budget=budget,
                     seed=number)
        require(verify(path)[1] == result and result["costs"]["calls"] == budget,
                "incomplete probe")
        return path, result

    study = {}
    for mode in ("same", "reseed", "extend", "single"):
        seen, visits, runs, folders = set(), 0, [], []
        for step in range(1 if mode == "single" else 4):
            path, result = probe(f"{mode}-{step}", number=seed+step if mode == "reseed" else seed,
                                 prior=folders[-1] if mode == "extend" and step else None,
                                 budget=128 if mode == "single" else 32)
            require(result["verdict"] == "PASS", "clean control")
            folders.append(path)
            rows = [c["mask"] for c in result["cases"]]
            require(len(rows) == len(set(rows)), "duplicate within run")
            if step and mode == "extend":
                require(set(rows) & seen == {rows[0]} and rows[0] == runs[0][0],
                        "unprotected or repeated probe")
            runs.append(rows)
            seen.update(rows)
            visits += len(rows)
            if step and mode == "extend":
                require(result["progress"]["visited"] == len(seen), "coverage accounting changed")
        if mode == "extend":
            require(write_history(folders, out/"history")["continuous"], "broken chain")
        require(visits*2 == 128, "unequal budget")
        hits = sum(any(point in row for row in runs) for point in range(256))
        study[mode] = dict(hits=hits, missed=256-hits, visits=visits, duplicates=visits-len(seen),
                           calls=2*visits, rows=runs)

    # A stable fault outside the original prefix, then an intentionally invalid
    # assumption: a previous clean extra starts changing under the same identity.
    first, second = study["extend"]["rows"][:2]
    new = "probe."+str(second[1])
    initial, before = probe("outside", fault=new)
    _, after = probe("found", fault=new, prior=initial)
    require((before["verdict"], after["verdict"]) == ("PASS","HOLD"), "lost the new probe")
    old = "probe."+str(first[1])
    _, skipped = probe("drift", fault=old, prior=initial)
    _, fresh = probe("drift-fresh", fault=old)
    require((skipped["verdict"], fresh["verdict"]) == ("PASS","HOLD"), "unexpected drift trace")
    study["controls"] = dict(persistent=new, prior=before["verdict"], extended=after["verdict"],
                             drift=old, missed_after_drift=skipped["verdict"],
                             fresh_after_drift=fresh["verdict"])
    return study


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--refund-paths", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    summary = dict(zones=regions(read(args.refund_paths)), series=compare(args.out))
    (args.out/"summary.json").write_text(pretty(summary), encoding="utf8")
    print(pretty(summary["zones"]))
