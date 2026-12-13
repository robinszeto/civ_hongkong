"""Yield mapping (build/yields.py) and growth (build/growth.py), HK edition."""

import unittest

from pipeline.build import growth, yields


def bess(year=2025, total=100, c=30, f=10, missing=()):
    by = {"Total": total, "C": c, "F": f}
    for k in missing:
        by.pop(k, None)
    return {"year": year, "basis": "年平均", "districts": {"A": {"by_industry": by}}, "total": {"by_industry": by}}


class BasisValueTest(unittest.TestCase):
    def test_gold_is_total_engagement(self):
        jobs = {"Total": 1234, "C": 100}
        self.assertEqual(yields.basis_value(("persons", "Total"), jobs), 1234)

    def test_production_sums_sections(self):
        jobs = {"C": 100, "F": 40}
        self.assertEqual(yields.basis_value(("persons", ["C", "F"]), jobs), 140)

    def test_a_missing_section_nulls_the_sum(self):
        jobs = {"C": 100}  # F missing
        self.assertIsNone(yields.basis_value(("persons", ["C", "F"]), jobs))

    def test_null_basis(self):
        self.assertIsNone(yields.basis_value(None, {"Total": 1}))

    def test_no_jobs(self):
        self.assertIsNone(yields.basis_value(("persons", "Total"), None))


class ChooseBasesTest(unittest.TestCase):
    def test_full_coverage_picks_the_basis(self):
        b = bess()
        b["districts"] = {c: {"by_industry": {"Total": 10, "C": 3, "F": 1}} for c in "ABCDEFGHIJKLMNOPQRST"}
        ids = list(b["districts"])
        chosen = yields.choose_bases(b, ids)
        self.assertEqual(chosen["gold"], ("persons", "Total"))
        self.assertEqual(chosen["production"], ("persons", ["C", "F"]))
        self.assertIsNone(chosen["food"])
        self.assertIsNone(chosen["science"])
        self.assertIsNone(chosen["culture"])

    def test_low_coverage_nulls_the_yield(self):
        b = bess()
        ids = [str(i) for i in range(10)]
        # gold (Total) covered by all 10; production (C+F) by only 7 → 70% < 75% → null
        b["districts"] = {i: {"by_industry": {"Total": 10, "C": 3, "F": 1} if int(i) < 7 else {"Total": 10}}
                          for i in ids}
        chosen = yields.choose_bases(b, ids)
        self.assertEqual(chosen["gold"], ("persons", "Total"))  # 10/10
        self.assertIsNone(chosen["production"])  # 7/10 = 70% < 75% → null everywhere

    def test_yield_defs_describe_nulls(self):
        b = bess()
        b["districts"] = {"A": {"by_industry": {"Total": 10}}}
        defs = yields.yield_defs(b, ["A"])
        by_key = {d["key"]: d for d in defs}
        self.assertEqual(by_key["gold"]["basis"], "employment:Total")
        self.assertIsNone(by_key["food"]["basis"])
        self.assertIn("沒有分區的第一級產業指標", by_key["food"]["description"])
        self.assertIn("就業", by_key["gold"]["description"])


class YieldsOfTest(unittest.TestCase):
    def test_values(self):
        bases = {"gold": ("persons", "Total"), "production": ("persons", ["C", "F"]),
                 "food": None, "science": None, "culture": None}
        jobs = {"Total": 500, "C": 200, "F": 50}
        y = yields.yields_of(bases, jobs)
        self.assertEqual(y["gold"], 500)
        self.assertEqual(y["production"], 250)
        self.assertIsNone(y["food"])


class GrowthTest(unittest.TestCase):
    def test_rate(self):
        self.assertAlmostEqual(growth.rate(105, 100), 0.05)
        self.assertIsNone(growth.rate(None, 100))
        self.assertIsNone(growth.rate(100, None))
        self.assertIsNone(growth.rate(200, 100))  # > 25% cap

    def test_window(self):
        self.assertEqual(growth.window(2025), [2020, 2025])
        self.assertIsNone(growth.window(2020))
        self.assertIsNone(growth.window(None))


if __name__ == "__main__":
    unittest.main()