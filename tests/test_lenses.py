"""build/lenses.py: log display bounds, density arithmetic and per-hex expansion."""

import unittest

from pipeline.build import lenses


class NiceBoundsTest(unittest.TestCase):
    def test_population_density_range(self):
        self.assertEqual(lenses._nice_bounds([1090, 59400]), [1000, 100000])

    def test_employment_density_range(self):
        self.assertEqual(lenses._nice_bounds([381, 42025]), [200, 50000])

    def test_domain_always_spanning(self):
        lo, hi = lenses._nice_bounds([900, 910])
        self.assertLess(lo, 900)
        self.assertGreater(hi, 910)


class PctBoundsTest(unittest.TestCase):
    def test_degree_share_range(self):
        self.assertEqual(lenses._pct_bounds([0.185, 0.503]), [0.15, 0.55])

    def test_domain_always_spanning(self):
        lo, hi = lenses._pct_bounds([0.30, 0.31])
        self.assertLessEqual(lo, 0.30)
        self.assertGreaterEqual(hi, 0.31)
        self.assertGreater(hi, lo)


class LinearBoundsTest(unittest.TestCase):
    def test_income_range(self):
        self.assertEqual(lenses._linear_bounds([24900, 45000], 5000), [20000, 45000])

    def test_age_range(self):
        self.assertEqual(lenses._linear_bounds([42, 51], 2), [42, 52])


class DensityTest(unittest.TestCase):
    def test_population_density(self):
        row = {"population": 500_000, "area_km2": 20.0}
        self.assertEqual(lenses._density(row, "population"), 25_000)

    def test_missing_or_zero_is_null(self):
        self.assertIsNone(lenses._density({"population": 1, "area_km2": 0}, "population"))
        self.assertIsNone(lenses._density({"area_km2": 10}, "employed"))
        self.assertIsNone(lenses._density({"employed": 5, "area_km2": None}, "employed"))


class PerCellTest(unittest.TestCase):
    def test_district_values_expand_to_their_hexes(self):
        world = {"owner": [0, -1, 1, -2], "states": ["A", "B"]}
        self.assertEqual(lenses._per_cell(world, {"A": 10, "B": 20}), [10, None, 20, None])


if __name__ == "__main__":
    unittest.main()
