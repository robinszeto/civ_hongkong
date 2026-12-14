"""The terrain sources' grid readers: the DTM's 0 = water masking, the GEBCO ASCII reader, the frame window."""

import io
import unittest

from pipeline.core.hk80 import hk80_to_wgs84
from pipeline.sources import gebco, hk_dtm

DTM_HEADER = "ncols 4\nnrows 4\nxllcorner 830000\nyllcorner 830000\ncellsize 5\nNODATA_value -9999\n"


def dtm_grid(rows):
    return io.StringIO(DTM_HEADER + "\n".join(" ".join(str(v) for v in r) for r in rows) + "\n")


class HkDtmTest(unittest.TestCase):
    def test_read_header_and_window(self):
        f = dtm_grid([[1] * 4] * 4)
        hdr = hk_dtm.read_header(f)
        self.assertEqual(hdr["ncols"], 4)
        self.assertEqual(hdr["cellsize"], 5)
        # the tiny fixture lies inside the map frame, so the window is the whole raster
        self.assertEqual(hk_dtm.window(hdr), (0, 4, 0, 4))

    def test_real_raster_window_covers_the_territory(self):
        hdr = {"ncols": 12751.0, "nrows": 9601.0, "xllcorner": 799997.5, "yllcorner": 799997.5, "cellsize": 5.0}
        # the 5 m raster is smaller than the 92 × 69 km map frame: whole raster, no clipping inside it
        self.assertEqual(hk_dtm.window(hdr), (0, 9601, 0, 12751))

    def test_zero_sea_and_nodata_are_dropped(self):
        rows = [
            [100, 0, 50, -9999],
            [0, 20, 30, 40],
            [7, 8, 9, 10],
            [11, 12, 13, 14],
        ]
        f = dtm_grid(rows)
        lat, lon, alt, slope, aspect = hk_dtm.read_samples(f, hk_dtm.read_header(f), stride=1)
        self.assertNotIn(0, alt)
        self.assertNotIn(-9999, alt)
        self.assertEqual(alt, [100, 50, 20, 30, 40, 7, 8, 9, 10, 11, 12, 13, 14])
        # first cell is the north-west corner: centre (830002.5, 830017.5) in HK80 grid
        exp_lon, exp_lat = hk80_to_wgs84(830002.5, 830017.5)
        self.assertAlmostEqual(lon[0], round(exp_lon, 4), places=4)
        self.assertAlmostEqual(lat[0], round(exp_lat, 4), places=4)

    def test_stride_samples_a_lattice(self):
        rows = [[10] * 4 for _ in range(4)]
        f = dtm_grid(rows)
        lat, lon, alt, slope, aspect = hk_dtm.read_samples(f, hk_dtm.read_header(f), stride=2)
        self.assertEqual(len(alt), 4)  # rows 0,2 × cols 0,2

    def test_slope_and_aspect_follow_the_gradient(self):
        # values rise 20 m per 5 m cell eastwards: slope 4 m/m (4000 m/km, capped at 2000), aspect due east (90°)
        rows = [[100 + 20 * c for c in range(6)] for _ in range(6)]
        f = dtm_grid(rows)
        rows_hdr = hk_dtm.read_header(f)
        lat, lon, alt, slope, aspect = hk_dtm.read_samples(f, rows_hdr, stride=1)
        mid = 2 * 6 + 2  # interior cell, away from the one-sided edges
        self.assertGreaterEqual(slope[mid], 2000)
        self.assertAlmostEqual(aspect[mid], 90, delta=1)


GEBCO_HEADER = (
    "ncols 4\nnrows 3\nxllcorner 114.0\nyllcorner 22.2\ncellsize 0.004166666667\nNODATA_value -32767\n"
)


class GebcoTest(unittest.TestCase):
    def test_read_grid(self):
        rows = [
            [-26, -15, -9, 3],
            [-4, -3, 0, 20],
            [-32767, 5, 6, 7],
        ]
        f = io.StringIO(GEBCO_HEADER + "\n".join(" ".join(str(v) for v in r) for r in rows) + "\n")
        lat, lon, alt = gebco.read_grid(f)
        self.assertEqual(len(alt), 11)  # 12 cells minus the one NODATA
        self.assertNotIn(-32767, alt)
        self.assertEqual(alt[:4], [-26, -15, -9, 3])
        # first row is the northern edge; cell centres are half a cell in from the corner
        self.assertAlmostEqual(lat[0], round(22.2 + (3 - 0.5) * 0.004166666667, 4), places=6)
        self.assertAlmostEqual(lon[0], round(114.0 + 0.5 * 0.004166666667, 4), places=6)
        self.assertAlmostEqual(lat[4], round(22.2 + (3 - 1.5) * 0.004166666667, 4), places=6)

    def test_row_length_is_checked(self):
        f = io.StringIO(GEBCO_HEADER + "1 2 3\n")
        with self.assertRaises(ValueError):
            gebco.read_grid(f)


if __name__ == "__main__":
    unittest.main()
