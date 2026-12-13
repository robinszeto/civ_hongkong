"""World builder helpers (build/world.py) and states helpers (build/states.py), HK edition."""

import unittest
from collections import Counter

from pipeline.build import states, world
from pipeline.core.hexgrid import HexGrid


class ValleyFloorTest(unittest.TestCase):
    def test_flat_lowland_with_a_range_at_the_edge(self):
        self.assertTrue(world.is_valley_floor([10, 15, 20, 25, 30, 35, 40, 45, 50, 400]))

    def test_real_mountains(self):
        self.assertFalse(world.is_valley_floor([300, 400, 500, 600, 700, 800, 900]))

    def test_too_few_samples(self):
        self.assertFalse(world.is_valley_floor([10, 20, 400]))


class CoverTest(unittest.TestCase):
    def test_urban_threshold_wins(self):
        c = Counter({"developed": world.URBAN_MIN_PCT, "cropland": 100 - world.URBAN_MIN_PCT})
        self.assertEqual(world.dominant_cover(c, 100), world.URBAN_ID)

    def test_forest_type(self):
        c = Counter({"forest_evergreen": 30, "forest_mixed": 25, "cropland": 40})
        self.assertEqual(world.dominant_cover(c, 95), 2)  # forest (55) beats cropland; evergreen is the largest type

    def test_largest_group(self):
        self.assertEqual(world.dominant_cover(Counter({"barren": 60, "grassland": 40}), 100), 10)
        self.assertEqual(world.dominant_cover(Counter({"pasture": 60, "cropland": 40}), 100), 6)

    def test_no_land(self):
        self.assertEqual(world.dominant_cover(Counter({"water": 100}), 0), 0)

    def test_cover_ids_match_contract(self):
        ids = [cid for cid, *_ in world.COVER]
        self.assertEqual(ids, list(range(1, 12)))  # fixed contract ids 1..11
        keys = [key for _, key, *_ in world.COVER]
        self.assertEqual(len(keys), len(set(keys)))


class ReliefTest(unittest.TestCase):
    def test_classes(self):
        self.assertEqual(world.classify_relief(20, 10), world.FLAT)
        self.assertEqual(world.classify_relief(100, 80), world.HILLS)
        self.assertEqual(world.classify_relief(200, 200), world.MOUNTAINS)
        self.assertEqual(world.classify_relief(520, 30), world.MOUNTAINS)  # high mean, low spread
        self.assertEqual(world.classify_relief(800, 150), world.PEAKS)


class GeometryTest(unittest.TestCase):
    def test_clip_polyline(self):
        pts = [(-5.0, 5.0), (5.0, 5.0), (15.0, 5.0)]
        pieces = world.clip_polyline(pts, 10.0, 10.0)
        self.assertEqual(len(pieces), 1)
        self.assertAlmostEqual(pieces[0][0][0], 0.0)
        self.assertAlmostEqual(pieces[0][-1][0], 10.0)

    def test_clip_polyline_two_pieces(self):
        pts = [(-5.0, 5.0), (15.0, 5.0)]
        pieces = world.clip_polyline(pts, 10.0, 10.0)
        self.assertEqual(len(pieces), 1)  # one run through the middle

    def test_join_lines(self):
        a = [(0.0, 0.0), (1.0, 0.0)]
        b = [(1.0, 0.0), (2.0, 0.0)]
        joined = world.join_lines([a, b])
        self.assertEqual(len(joined), 1)
        self.assertEqual(len(joined[0]), 3)

    def test_production_grid(self):
        want = HexGrid.covering(world.MAP_WIDTH_KM, world.MAP_HEIGHT_KM, world.HEX_RADIUS_KM)
        self.assertTrue(world.is_production_grid({"radius": want.radius, "cols": want.cols, "rows": want.rows}))
        self.assertFalse(world.is_production_grid({"radius": want.radius, "cols": 3, "rows": 2}))


class StatesTest(unittest.TestCase):
    def test_text_em(self):
        self.assertEqual(states.text_em("中西區"), 3.0)
        self.assertAlmostEqual(states.text_em("AB"), 1.2)

    def test_label_anchor(self):
        g = HexGrid(0.5, 12, 10)
        owner = [0 if 2 <= g.col_row(i)[0] <= 9 and 2 <= g.col_row(i)[1] <= 7 else -1 for i in range(g.size)]
        lab = states.label_anchor(g, owner, 0, "新界")
        self.assertIsNotNone(lab)
        self.assertGreaterEqual(lab["size"], states.MIN_LABEL_KM)
        self.assertLessEqual(lab["size"], states.MAX_LABEL_KM)
        self.assertIsNone(states.label_anchor(g, owner, 1, "離島"))

    def test_land_shares(self):
        w = {"owner": [0, 0, -1], "cover": [1, 2, 0],
             "pct": {k: [10, 20, 0] for k in states.PCT_KEYS}}
        w["pct"]["forest"] = [30, 40, 0]
        shares = states.land_shares(w, 0)
        self.assertAlmostEqual(shares["forest"], 0.35)
        self.assertIsNone(states.land_shares(w, 1))


if __name__ == "__main__":
    unittest.main()