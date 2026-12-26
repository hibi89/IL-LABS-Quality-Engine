"""Reproducible paired synthetic study. No oracle, other products or faults in the selector."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
from random import Random
from statistics import mean
from time import perf_counter_ns

from quality_engine.change_select import independent, search
from quality_engine.change_spec import validate
from quality_engine.contracts import canonical, digest, pretty, require

METHODS = ("legacy7", "balanced", "auto", "boundary", "random", "explore",
           "static", "enabled", "disabled")
KINDS = ("off", "on", "two_on", "two_off")
CAPS = (8, 12, 16)


def project(method):
    flow = dict(id="probe", mode="query", fields=["code"], steps=[], initial=None, exclude=[])
    if method in ("enabled", "disabled"):
        flow["emphasis"] = method
    return dict(schema="qe-change/1", tenant="lab", project="flags", input_version="1",
                environment="isolated", source_kind="synthetic", axes=list("ABCDEFGH"),
                flows=[flow], mandatory=[], pairwise=False)


def policy(method):
    return "explore" if method in ("enabled", "disabled") else method


def encode(table):
    # A finite anonymous equality relation. Never order by the magnitude of a code.
    ids = {}
    return [ids.setdefault(canonical(value), len(ids)) for value in table]


def order(method, seed, lookup, cap=16):
    spec = project(method)
    cases = validate(spec)
    initial, = independent(cases, {}, 1, seed)
    rows = []

    def record(case, reason):
        if len(rows) == cap:
            return None
        rows.append(case.mask)
        return "ok", (), lookup(case.mask)

    signal = record(cases[initial], "independent")
    search(spec, cases, policy(method), seed, {initial: signal}, record)
    require(len(rows) == len(set(rows)) == cap, "incorrect budget")
    return rows


def faults(product, seed):
    """Eight targets with a shared condition for the two opposite polarities."""
    rng = Random(902000 + 1000 * product + seed)
    for axis in range(8):
        others = [i for i in range(8) if i != axis]
        selected = rng.sample(others, rng.randint(1, 4))
        mask = sum(1 << i for i in selected)
        value = rng.randrange(256) & mask
        a, b, c = rng.sample(others, 3)
        two, one = (1 << a) | (1 << b), 1 << c
        yield axis, ((mask, value, False), (mask, value, True),
                     (two | one, two, False), (two | one, one, True))


def redirect(m, axis, rule):
    mask, value, enabled = rule
    if m & mask != value:
        return m
    flag = 1 << axis
    return (m | flag) if enabled else (m & ~flag)


def paired(tables, output, repetitions=150, *, start=62000):
    """Write complete per-direction, per-rule first-confirmation calls. Zero means missed."""
    require(1 <= repetitions <= 150, "expected 1..150 repetitions")
    for data in tables:
        require(len(data) == 256, "full observations required")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    began = perf_counter_ns()
    with (output/"traces.csv").open("x", encoding="ascii", newline="") as ft, (
            output/"hits.csv").open("x", encoding="ascii", newline="") as fh:
        traces = csv.writer(ft)
        hits = csv.writer(fh)
        traces.writerow(["product", "seed", "method"] + [f"m{i}" for i in range(1, 17)])
        hits.writerow(["product", "seed", "axis", "kind", "reachable"] + list(METHODS))
        for seed in range(start, start + repetitions):
            # Cache only identical observation prefixes across runs of a fixed policy.
            cache = {}
            for p, table in enumerate(tables):
                paths = []
                for method in METHODS:
                    if method in ("random", "boundary", "static") and method in cache:
                        path = cache[method]
                    else:
                        path = order(method, seed, table.__getitem__)
                        cache[method] = path
                    paths.append(path)
                    traces.writerow([p, seed, method, *path])
                require(len({rows[0] for rows in paths}) == 1, "independent inputs differ")
                for axis, rules in faults(p, seed):
                    for kind, rule in zip(KINDS, rules):
                        found = {m for m in range(256)
                                 if table[redirect(m, axis, rule)] != table[m]}
                        costs = [next((2*i for i, m in enumerate(path, 1) if m in found), 0)
                                 for path in paths]
                        hits.writerow([p, seed, axis, kind, int(bool(found)), *costs])
            if (seed - start + 1) % 10 == 0:
                print(f"{seed - start + 1}/{repetitions}", flush=True)
                ft.flush()
                fh.flush()
    summary = aggregate(output/"hits.csv", len(tables), repetitions)
    summary.update(first_seed=start, repetitions=repetitions, elapsed_ns=perf_counter_ns()-began,
                   data_id=digest(tables), synthetic_only=True)
    with (output/"summary.json").open("x", encoding="utf8") as f:
        f.write(pretty(summary))
    return summary


def interval(deltas):
    rng = Random(340190)
    n = len(deltas)
    samples = sorted(sum(rng.choices(deltas, k=n))/n for _ in range(10000))
    return [round(samples[249], 3), round(samples[9749], 3)]


def aggregate(path, count, repetitions, *, even_only=True, bootstrap=True):
    sums = defaultdict(int)
    seen = set()
    with path.open(encoding="ascii", newline="") as f:
        for row in csv.DictReader(f):
            p, kind = int(row["product"]), row["kind"]
            name = p, row["seed"], row["axis"], kind
            require(name not in seen and 0 <= p < count and kind in KINDS, "unexpected experiment")
            seen.add(name)
            sums[p, kind, "reachable"] += int(row["reachable"])
            for method in METHODS:
                calls = int(row[method])
                require(0 <= calls <= 32 and (not even_only or not calls % 2), "incorrect confirmation cost")
                for cap in CAPS:
                    hit = 0 < calls <= cap*2
                    sums[p, kind, cap, method] += int(hit)
                    sums[p, kind, cap, method, "cost"] += calls if hit else cap*2
    require(len(seen) == count*repetitions*8*len(KINDS), "incomplete study")
    output = {}
    denominator = repetitions*8
    for kind in KINDS:
        out = output[kind] = dict(reachable=[sums[p, kind, "reachable"] for p in range(count)])
        for cap in CAPS:
            results = out[str(cap)] = {}
            for method in METHODS:
                hits = [sums[p, kind, cap, method] for p in range(count)]
                diff = [(v-sums[p, kind, cap, "auto"])*100/denominator for p, v in enumerate(hits)]
                calls = sum(sums[p, kind, cap, method, "cost"] for p in range(count))
                results[method] = dict(hits=hits, missed=count*denominator-sum(hits),
                        rate=round(100*mean(hits)/denominator, 3),
                        mean_calls_capped=round(calls/count/denominator, 3),
                        delta_auto=round(mean(diff), 3))
                if bootstrap and cap == 16 and count >= 2 and method in ("explore", "enabled", "disabled"):
                    loo = [(sum(diff)-v)/(count-1) for v in diff]
                    results[method].update(interval=interval(diff),
                                           leave_one_out=[round(min(loo), 3), round(max(loo), 3)])
    return dict(denominator_per_group=denominator*count, results=output)


def synthetic():
    return [[i for i in range(256)], [int(bool(i)) for i in range(256)],
            [int(i != 255) for i in range(256)], [(i & 31).bit_count() for i in range(256)],
            [int(i & 7 == 5) + 2*int(i & 24 == 16) for i in range(256)]]


def blind_check():
    # Every possible single hidden failure is evaluated against the no-hit prefix.
    for method in METHODS:
        rows = order(method, 62000, lambda m: 0)
        for cap in CAPS:
            require(sum(point in rows[:cap] for point in range(256)) == cap, "single-point bias")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=150)
    args = parser.parse_args()
    blind_check()
    result = paired(synthetic(), args.out, args.repeats)
    print("SYNTHETIC", result["denominator_per_group"], "per condition")
