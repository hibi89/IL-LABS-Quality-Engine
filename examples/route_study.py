"""Reproduce both frozen synthetic comparisons with an independent subset check."""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
from pathlib import Path
from random import Random
from time import perf_counter_ns

from quality_engine.contracts import pretty, require
from quality_engine.routes.planner import greedy, plan


def fixture(seed, constrained):
    rng = Random(seed)
    axes = list("abcdef" if constrained else "abcde")
    allowed = (rng.sample(range(64), rng.randint(18, 30)) if constrained else list(range(32)))
    k = rng.randint(4, 7 if constrained else 9)
    codes = list(range(k)) + rng.choices(range(k), k=len(allowed)-k)
    rng.shuffle(codes)
    table = [None] * (1 << len(axes))
    for m, c in zip(allowed, codes):
        table[m] = c
    return dict(schema="qe-routes/1", project="study", flow="check", axes=axes,
                routes=table, required=list(range(k)), fixed=allowed[:2] if constrained else [],
                budget=6 if constrained else 8, nodes=10000,
                pair_scope="suite" if constrained else "probes")


def exhaustive(request):
    """Enumerate every possible subset up to the row cap until a witness is found."""
    fixed = request["fixed"]
    width = len(request["axes"])
    table = {}
    for i, code in enumerate(request["routes"]):
        if code is None:
            continue
        row = f"{i:0{width}b}"
        fields = [4*j + int(row[a]+row[b], 2)
                  for j, (a, b) in enumerate(combinations(range(width), 2))]
        table[i] = sum(2**bit for bit in fields) + 2**(128+code)
    all_bits = base = 0
    candidates = []
    for i, mask in table.items():
        all_bits |= mask
        if i in fixed:
            base |= mask
        else:
            candidates.append(mask)
    for size in range(request["budget"]+1):
        for subset in combinations(candidates, size):
            got = base
            for mask in subset:
                got |= mask
            if got == all_bits:
                return size
    return None


def experiment(out, constrained, runs=150):
    out = Path(out)
    out.mkdir(exist_ok=False, parents=True)
    stats = Counter()
    start = 51000 if constrained else 40000
    for seed in range(start, start+runs):
        request = fixture(seed, constrained)
        rows, ms = {}, {}
        for arm in ([1, 64, 1024] if constrained else [1, 64]):
            t = perf_counter_ns()
            rows[str(arm)] = greedy(request, arm)
            ms[str(arm)] = (perf_counter_ns()-t)/1e6
        t = perf_counter_ns()
        result = plan(request)
        ms["qe"] = (perf_counter_ns()-t)/1e6
        rows["qe"] = result["probes"]
        if constrained:
            smallest = exhaustive(request)
            require((result["state"] != "READY" or smallest is not None)
                    and (result["state"] != "SHORT" or smallest is None)
                    and (smallest is None or result["lower"] <= smallest <= result["upper"]),
                    "subset check failed")
        else:
            smallest = "not_run"
        for arm, items in rows.items():
            stats[arm] += int(len(items) <= request["budget"])
        stats[result["state"]] += 1
        (out/f"{seed}.json").write_text(pretty(dict(seed=seed, rows=rows, result=result,
                                                   independent=smallest, ms=ms)), encoding="utf8")
    print(dict(stats))


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--constrained", action="store_true")
    args = parser.parse_args()
    experiment(args.out, args.constrained)
