"""Hong Kong 1980 Grid → WGS 84: reference values from pyproj (EPSG:2326 → EPSG:4326), ~mm agreement."""

import unittest

from pipeline.core.hk80 import hk80_to_wgs84, wgs84_to_hk80

# (easting, northing) → (lon, lat): pyproj 3.8, Transformer.from_crs(2326, 4326), always_xy
GRID_TO_LONLAT = {
    (800000.0, 800000.0): (113.825312393, 22.138010288),
    (830872.5, 830127.5): (114.124471780, 22.410451104),  # Tai Mo Shan, DTM peak cell
    (836694.05, 819069.79): (114.181009327, 22.310602344),  # grid origin
    (860000.0, 845000.0): (114.407587973, 22.544599004),
    (810000.0, 820000.0): (113.921919671, 22.318802379),
    (850000.0, 810000.0): (114.310070655, 22.228641728),
}

# (lon, lat) → (easting, northing), same transformer in the other direction
LONLAT_TO_GRID = {
    (114.158, 22.35): (834323.810, 823432.598),
    (113.7, 22.05): (787041.766, 790289.449),
    (114.6, 22.65): (879759.242, 856715.475),
    (114.1236, 22.4108): (830782.754, 830166.167),
}


class Hk80Test(unittest.TestCase):
    def test_grid_to_wgs84(self):
        for (e, n), (lon, lat) in GRID_TO_LONLAT.items():
            got_lon, got_lat = hk80_to_wgs84(e, n)
            self.assertAlmostEqual(got_lon, lon, places=7, msg=f"lon at {e},{n}")
            self.assertAlmostEqual(got_lat, lat, places=7, msg=f"lat at {e},{n}")

    def test_wgs84_to_grid(self):
        for (lon, lat), (e, n) in LONLAT_TO_GRID.items():
            got_e, got_n = wgs84_to_hk80(lon, lat)
            self.assertAlmostEqual(got_e, e, places=1, msg=f"easting at {lon},{lat}")
            self.assertAlmostEqual(got_n, n, places=1, msg=f"northing at {lon},{lat}")

    def test_round_trip_covers_the_dtm_raster(self):
        for e, n in [(799997.5, 799997.5), (863752.5, 848002.5), (830000.0, 830000.0)]:
            lon, lat = hk80_to_wgs84(e, n)
            back_e, back_n = wgs84_to_hk80(lon, lat)
            self.assertAlmostEqual(back_e, e, places=1)
            self.assertAlmostEqual(back_n, n, places=1)


if __name__ == "__main__":
    unittest.main()
