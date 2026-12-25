"""QE-W02. Compare fixed candidate sets by enumerating all possible hidden triggers."""
from itertools import combinations, product

from quality_engine.contracts import pretty, require
from quality_engine.matrix import matrix
from quality_engine.witness import probe_rows


def study():
    names = list("abcdefgh")
    rows, _ = matrix({k: ["0", "1"] for k in names}, [], "pairwise", 1)
    base = [{k: int(v) for k, v in row.items()} for row in rows]
    require(len(base) == 8, "baseline changed, re-register comparison")
    patterns = list(product((0, 1), repeat=4))
    even = [p for p in patterns if sum(p) % 2 == 0]
    stats = {k: dict.fromkeys(["cases", "pairwise", "neighbors", "parity"], 0)
             for k in ["d0", "d1", "d2", "d3", "d4", "wrong-axis"]}
    for axes in combinations(names, 4):
        substitute = next(k for k in names if k not in axes)
        for guess in patterns:
            hints = dict(zip(axes, guess))
            plans = {"pairwise": base, "neighbors": probe_rows(base, hints),
                     "parity": [{**row, **dict(zip(axes, p))} for row, p in zip(base, even)]}
            for group, actual, targets in [
                ("direction", axes, patterns), ("wrong-axis", (substitute, *axes[1:]), [guess])
            ]:
                covered = {m: {tuple(row[k] for k in actual) for row in plan}
                           for m, plan in plans.items()}
                for target in targets:
                    distance = sum(a != b for a, b in zip(guess, target))
                    bucket = stats[group if group == "wrong-axis" else f"d{distance}"]
                    bucket["cases"] += 1
                    for method, hits in covered.items():
                        bucket[method] += target in hits
    return stats


if __name__ == "__main__":
    print(pretty(study()))
