"""Cross-check protected pairs without using the generator's bit-pair implementation."""
from itertools import combinations
from random import Random
from unittest import TestCase

from quality_engine.change_select import POLICIES, independent, search
from quality_engine.change_spec import anchors, validate


def universe(width, masks):
    return {(i, (mask >> i) & 1, j, (mask >> j) & 1)
            for i, j in combinations(range(width), 2) for mask in masks}


def domains(random):
    # All nonempty feasible subsets of the two smallest input spaces.
    for width in (2, 3):
        for subset in range(1, 1 << (1 << width)):
            masks = [m for m in range(1 << width) if (subset >> m) & 1]
            yield width, {"a": masks}, subset % 3, subset // 3 % 3, bool(subset % 2)
    for width in range(4, 9):
        for count in (1, 2, 8):
            for i, size in enumerate((1, 5, 14, 1 << (width - 1))):
                samples = {f"case{n}": random.sample(range(1 << width), size)
                           for n in range(count)}
                yield width, samples, 3, 4, bool(i % 2)
    yield 8, {f"c{n}": list(range(256)) for n in range(8)}, 8, 8, True


class ChangeDomains(TestCase):
    def test_feasible_pairs_and_complete_traversal(self):
        random = Random(916252)
        n_projects = n_flows = n_searches = 0
        for width, raw, pinned, approved, mixed in domains(random):
            axes = list("ABCDEFGH")[:width]
            flows = []
            for name, masks in raw.items():
                sequence = mixed and len(flows) % 2 == 0
                flows.append(dict(
                    id=name, mode="sequence" if sequence else "query", fields=["total"],
                    initial={"k": 1} if sequence else None,
                    exclude=sorted(set(range(1 << width)) - set(masks)),
                    steps=[dict(action="start"), dict(action="repeat", when=axes[0])]
                    if sequence else []))
            ids = [f"{n}.{m}" for n, masks in raw.items() for m in sorted(masks)]
            mandatory = random.sample(ids, min(pinned, len(ids)))
            pins = dict.fromkeys(random.sample(ids, min(approved, len(ids))))
            spec = dict(schema="qe-change/1", project="cart", tenant="test", input_version="i1",
                        environment="dev", source_kind="synthetic", axes=axes, flows=flows,
                        mandatory=mandatory, pairwise=True)
            cases = validate(spec)
            self.assertEqual(list(cases), ids)
            fixed = anchors(spec, cases, pins)
            self.assertTrue((set(mandatory) | set(pins)) <= fixed.keys() <= cases.keys())
            for name, masks in raw.items():
                control = [cases[k].mask for k in fixed if cases[k].flow == name]
                self.assertEqual(universe(width, masks), universe(width, control))
                n_flows += 1
            sample = independent(cases, fixed, 3, 115)
            self.assertFalse(set(sample) & set(fixed))
            self.assertEqual(len(set(sample)), min(3, len(cases) - len(fixed)))
            n_projects += 1
            for policy in POLICIES:
                for previous in ([], [*fixed, *sample]):
                    initial = {k: ("ok", (), str(cases[k].mask % 5)) for k in previous}
                    visited = set(initial)

                    def probe(case, reason):
                        self.assertIn(case.id, cases)
                        self.assertNotIn(case.id, visited)
                        visited.add(case.id)
                        if case.mask % 17 == 4:
                            return "unavailable", (), ()
                        return "ok", (), str(case.mask % 5)

                    search(spec, cases, policy, 13, initial, probe)
                    self.assertEqual(visited, set(cases), (policy, width, len(flows)))
                    n_searches += 1
        self.assertEqual((n_projects, n_flows), (331, 498))
        self.assertEqual(n_searches, 2 * n_projects * len(POLICIES))
