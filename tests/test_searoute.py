"""Water-only ferry routing on a synthetic hex grid."""

import unittest

from pipeline.build.searoute import WaterRouter
from pipeline.core.hexgrid import HexGrid


def grid_with_wall(wall_rows):
    g = HexGrid(1.0, 7, 7)
    owner = [-1] * g.size
    water = [1] * g.size
    for row in wall_rows:
        i = g.index(3, row)
        owner[i] = 0
        water[i] = 0
    return g, owner, water


class WaterRouteTest(unittest.TestCase):
    def test_route_goes_around_a_headland(self):
        g, owner, water = grid_with_wall(range(1, 6))  # wall leaves open water at rows 0 and 6
        router = WaterRouter(g, owner, water)
        pts = [g.center(0, 3), g.center(6, 3)]
        route = router.route(pts)
        self.assertIsNotNone(route)
        self.assertGreater(len(route), 2)
        self.assertTrue(router._polyline_water(route))
        self.assertTrue(any(g.col_row(g.cell_at(x, y))[1] != 3 for x, y in route))

    def test_no_route_when_land_separates_the_water(self):
        g, owner, water = grid_with_wall(range(7))  # full wall from top to bottom
        router = WaterRouter(g, owner, water)
        self.assertIsNone(router.route([g.center(0, 3), g.center(6, 3)]))

    def test_route_is_clipped_to_the_grid(self):
        g, owner, water = grid_with_wall(())
        router = WaterRouter(g, owner, water)
        route = router.route([(-20.0, g.center(0, 3)[1]), (40.0, g.center(0, 3)[1])])
        self.assertIsNotNone(route)
        W = g.cols * (3 ** 0.5) * g.radius
        H = g.rows * 1.5 * g.radius
        for x, y in route:
            self.assertGreaterEqual(x, 0)
            self.assertLessEqual(x, W)
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(y, H)
        self.assertTrue(router._polyline_water(route))

    def test_land_segment_is_rejected(self):
        g, owner, water = grid_with_wall([3])
        router = WaterRouter(g, owner, water)
        self.assertFalse(router._segment_water(g.center(2, 3), g.center(4, 3)))


if __name__ == "__main__":
    unittest.main()
