"""Cost ablation for deterministic, single-build, single-call queries only."""
from pathlib import Path
import argparse
import csv

from quality_engine.contracts import digest, pretty, require
from .change_study import METHODS, CAPS, KINDS, order, faults, redirect, synthetic, aggregate


def confirmation(position, effort):
    """Calls through the second observation of a first signal, using 1-based positions."""
    if effort == "strict":
        return 2*position
    if effort == "optimistic":
        return position + 1
    # One protected independent input; every eighth subsequent query gets a second look.
    require(effort == "triage", "unknown effort")
    return 2 if position == 1 else position + 2 + (position-2)//8


def controls(effort, cap):
    positions = [i for i in range(1, 2*cap+1) if confirmation(i, effort) <= 2*cap]
    double = (len(positions) if effort == "strict" else 0 if effort == "optimistic"
              else sum((i-1) % 8 == 0 for i in positions))
    return dict(distinct=len(positions), repeated=double, once=len(positions)-double)


def paired(tables, destination, repetitions=150):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    require(1 <= repetitions <= 150 and all(len(t) == 256 for t in tables), "invalid design")
    modes = ("strict", "triage", "optimistic")
    outputs = {mode: (destination / (mode+".csv")).open("x", encoding="ascii", newline="")
               for mode in modes}
    try:
        writers = {mode: csv.writer(stream) for mode, stream in outputs.items()}
        for writer in writers.values():
            writer.writerow(["product", "seed", "axis", "kind", "reachable"] + list(METHODS))
        with (destination/"paths.csv").open("x", encoding="ascii", newline="") as stream:
            paths = csv.writer(stream)
            paths.writerow(["product", "seed", "method"] + [f"m{i}" for i in range(1, 32)])
            for seed in range(75000, 75000 + repetitions):
                cache = {}
                for p, table in enumerate(tables):
                    traces = []
                    for method in METHODS:
                        if method not in cache or method not in ("boundary", "random", "static"):
                            cache[method] = order(method, seed, table.__getitem__, 31)
                        traces.append(cache[method])
                        paths.writerow([p, seed, method, *cache[method]])
                    require(len({seq[0] for seq in traces}) == 1, "unequal control")
                    for axis, rules in faults(p, seed):
                        for kind, rule in zip(KINDS, rules):
                            hits = {m for m in range(256) if table[redirect(m, axis, rule)] != table[m]}
                            first = [next((i for i, m in enumerate(t, 1) if m in hits), 0) for t in traces]
                            for mode, writer in writers.items():
                                calls = [confirmation(i, mode) if i else 0 for i in first]
                                writer.writerow([p, seed, axis, kind, int(bool(hits))] +
                                                [n if n <= 32 else 0 for n in calls])
                if seed % 10 == 9:
                    print(f"{seed-74999}/{repetitions}", flush=True)
    finally:
        for stream in outputs.values():
            stream.close()
    report = {mode: aggregate(destination / (mode+".csv"), len(tables), repetitions,
                              even_only=False, bootstrap=False) for mode in modes}
    from .change_study import interval
    for kind in KINDS:
        for cap in CAPS:
            strict = report["strict"]["results"][kind][str(cap)]
            triage = report["triage"]["results"][kind][str(cap)]
            for method in METHODS:
                delta = [(t-s)*100/(8*repetitions)
                         for t, s in zip(triage[method]["hits"], strict[method]["hits"])]
                row = triage[method]
                row["delta_strict"] = round(sum(delta)/len(delta), 3)
                row["worst_delta"] = round(min(delta), 3)
                if method == "auto" and cap == 16:
                    row["interval_vs_strict"] = interval(delta)
    report["controls"] = {mode: {str(cap): controls(mode, cap) for cap in CAPS} for mode in modes}
    report["data_id"] = digest(tables)
    (destination/"summary.json").write_text(pretty(report), encoding="utf8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=150)
    args = parser.parse_args()
    paired(synthetic(), args.out, args.repeats)
