import math
import unittest
from itertools import combinations, product

from quality_engine.contracts import Invalid
from quality_engine.math_tools import angle, cosine, motion, trajectory
from quality_engine.matrix import matrix, walk


class CoverageTests(unittest.TestCase):
    def test_composite_grid(self):
        rows = list(walk(1680, 17, 12))
        self.assertEqual(rows[:2], [12, 29])
        self.assertEqual(sorted(rows), list(range(1680)))
        with self.assertRaises(Invalid):
            list(walk(1680, 7))

    def test_every_pair_with_independent_enumeration(self):
        axes = {f"d{i}": [str(x) for x in range(size)]
                for i, size in enumerate([5, 7, 3, 2, 2, 4])}
        pin = {k: v[-1] for k, v in axes.items()}
        rows, info = matrix(axes, [pin], "pairwise", 17)
        self.assertEqual(rows[0], pin)
        self.assertLess(len(rows), 1680)
        for a, b in combinations(axes, 2):
            self.assertEqual({(r[a], r[b]) for r in rows}, set(product(axes[a], axes[b])))
        again = matrix(dict(reversed(list(axes.items()))), [pin], "pairwise", 17)
        self.assertEqual(again, (rows, info))

    def test_single_axis_and_full(self):
        rows, _ = matrix({"x": ["a", "b"]}, [], "pairwise", 1)
        self.assertEqual(len(rows), 2)
        grid = {key: ["a", "b"] for key in "xyz"}
        rows, _ = matrix(grid, [], "full", 3)
        self.assertEqual(len({tuple(r.values()) for r in rows}), 8)

    def test_invalid_grid(self):
        for grid in [{}, {"x": ["A", "A"]}, {"x": []},
                     {name: list("abcdefghi") for name in "abcd"}]:
            with self.assertRaises(Invalid):
                matrix(grid, [], "full", 1)
        with self.assertRaises(Invalid):
            matrix({"x": ["A"]}, [{"x": "B"}], "pairwise", 1)


class MathTests(unittest.TestCase):
    def test_motion(self):
        samples = list(motion(1000))
        self.assertEqual(samples[0], (0, 0, 0, 0))
        self.assertEqual(samples[-1], (1, 1, 0, 0))
        self.assertAlmostEqual(samples[500][2], 2)
        self.assertAlmostEqual(samples[100][1], 0.00645107162113)
        self.assertTrue(all(a[1] <= b[1] for a, b in zip(samples, samples[1:])))

    def test_angle(self):
        self.assertAlmostEqual(cosine([1, 2], [2, 4]), 1)
        self.assertEqual(angle([1, 0], [0, 1]), 90)
        self.assertIsNone(angle([0], [1]))

    def test_direct_but_wrong(self):
        result = trajectory([[90], [65], [50]], [100])
        self.assertEqual(result["efficiency"], 1)
        self.assertEqual(result["state"], "AWAY")
        self.assertEqual(result["goal_angle_deg"], 180)
        self.assertEqual(result["gain"], -15)

    def test_backtrack(self):
        loop = trajectory([[70, 80], [75, 80], [70, 80]], [100, 100])
        self.assertEqual(loop["efficiency"], 0)
        self.assertTrue(loop["revisited_vector"])
        self.assertEqual(loop["turn_deg"], 180)

    def test_incomplete_stationary_and_baseline(self):
        self.assertEqual(trajectory([[3]], [4])["state"], "BASELINE")
        self.assertEqual(trajectory([[3], None, [4]], [4])["state"], "INCOMPLETE")
        same = trajectory([[3], [3]], [4])
        self.assertIsNone(same["efficiency"])
        self.assertIsNone(same["goal_angle_deg"])
        self.assertEqual(same["state"], "STALLED")
        self.assertTrue(math.isclose(trajectory([[0], [100]], [100])["net_gain"], 100))
