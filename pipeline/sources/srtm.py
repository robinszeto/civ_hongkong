"""SRTM 30 m land elevation — fallback for land the territory-wide DTM does not cover.

The main land source is now the Lands Department 5 m DTM (`hk_dtm`), which covers Hong Kong itself. The map
frame also shows the neighbouring mainland (fogged foreign land) and a margin of sea, and the DTM stops at
the territory: without SRTM those hexes would fall back to GEBCO's 15 arc-second land surface, which is far
too coarse to tell a Shenzhen hillside from a plain (the build showed 327 → 156 "hills" hexes on the
mainland). So SRTM stays as the fallback: it is read only where a hex has no DTM sample.

SRTM (NASA/USG Shuttle Radar Topography Mission, 1 arc-second ≈ 30 m) is distributed as 1°×1° HGT tiles
through Mapbox's public `elevation-tiles-prod` bucket (the same public SRTM distribution many open-source
tools use):

    https://s3.amazonaws.com/elevation-tiles-prod/skadi/N22/N22E113.hgt.gz
    https://s3.amazonaws.com/elevation-tiles-prod/skadi/N22/N22E114.hgt.gz

Each file gunzips to a raw big-endian int16 raster, 3601×3601 samples, first sample = north-west corner.
The map frame (core/geo.py: lon 113.71–114.61°E, lat 22.04–22.67°N) fits inside the N22 band, so two tiles
cover it. We sample every 5th point (150 m grid, ~29 samples per 500 m hex); SRTM voids (-32768) and the
ocean (SRTM is a land DEM; values over water are ~0 or void) are dropped — ocean depth comes from the GEBCO
source instead. Each sample also carries the slope (m/km) and aspect (degrees) of its local gradient, which the
world builder turns into the per-hex hillshade. Output is the same parallel-array shape as chinaciv's etopo
interim: {lat: [], lon: [], alt: [], slope: [], aspect: []}.
"""

from __future__ import annotations

import gzip
import math
import struct

from ..core.source import Source, SourceInfo

BASE = "https://s3.amazonaws.com/elevation-tiles-prod/skadi"
TILES = [("N22", "N22E113"), ("N22", "N22E114")]  # (band directory, tile name); lon 113–115, lat 22–23
STRIDE = 5  # sample every 5th arc-second (~150 m)
VOID = -32768
# sampling window = map frame + a small pad (degrees)
LAT_S, LAT_N = 22.02, 22.69
LON_W, LON_E = 113.69, 114.64


class Srtm(Source):
    info = SourceInfo(
        id="srtm",
        title="SRTM 30 米地形（NASA/USG 太空人雷達地形任務）——鄰地與 DTM 無覆蓋處的補位",
        publisher="NASA / USG（Shuttle Radar Topography Mission）；經 Mapbox elevation-tiles-prod 公共存儲分發",
        homepage="https://www.earthdata.nasa.gov/learn/tutorials/j-URS-42733306srtm",
        license="SRTM 數據屬公有領域（美國政府作品）；分發副本來自 Mapbox 公共桶",
        description="SRTM 1 角秒（約 30 米）數字高程模型，1°×1° HGT tiles（N22E113、N22E114，覆蓋地圖框架）。"
        "每 5 點取 1（約 150 米網格，每個 500 米六邊形約 29 個採樣點）；SRTM 空洞（-32768）與海洋採樣丢棄，"
        "海洋深度另取自 GEBCO。香港陸地高程以地政總署 5 米 DTM 為準（hk_dtm），本數據只作補位："
        "地圖框架內的鄰地（內地）以及 DTM 沒有覆蓋的格子。",
        used_for=["鄰地（內地）地形", "DTM 無覆蓋處的補位"],
    )

    def fetch(self, force: bool = False) -> None:
        for band, tile in TILES:
            self.download(f"{BASE}/{band}/{tile}.hgt.gz", f"{tile}.hgt.gz", force=force, expect_binary=True)

    def process(self):
        lat, lon, alt, slope, aspect = [], [], [], [], []
        for band, tile in TILES:
            tile_lon0 = int(tile[4:])    # e.g. "N22E113" → 113
            tile_lat0 = int(tile[1:3])   # → 22  (north edge = tile_lat0 + 1)
            with gzip.open(self.raw_dir / f"{tile}.hgt.gz", "rb") as f:
                raw = f.read()
            n = 3601
            if len(raw) != n * n * 2:
                raise ValueError(f"{tile}: unexpected HGT size {len(raw)}")

            def value(r: int, c: int) -> float | None:
                """Sample at (r, c), or None outside the tile / at a void."""
                if not (0 <= r < n and 0 <= c < n):
                    return None
                v = struct.unpack_from(">h", raw, (r * n + c) * 2)[0]
                return None if v == VOID else float(v)

            # row 0 = north edge (lat0+1), col 0 = west edge (lon0); big-endian int16
            r0 = max(0, int((tile_lat0 + 1 - LAT_N) * 3600))
            r1 = min(n, int((tile_lat0 + 1 - LAT_S) * 3600) + 1)
            c0 = max(0, int((LON_W - tile_lon0) * 3600))
            c1 = min(n, int((LON_E - tile_lon0) * 3600) + 1)
            for r in range(r0, r1, STRIDE):
                la = tile_lat0 + 1 - r / 3600.0
                base = r * n
                dx = 30.0 * math.cos(math.radians(la))  # E-W spacing of an arc-second column, metres
                dy = 30.0  # N-S spacing of an arc-second row, metres
                for c in range(c0, c1, STRIDE):
                    v = struct.unpack_from(">h", raw, (base + c) * 2)[0]
                    if v == VOID or v <= 0:  # voids and the ocean (SRTM is a land DEM; water reads ~0 or below)
                        continue
                    east, west = value(r, c + STRIDE), value(r, c - STRIDE)
                    north, south = value(r - STRIDE, c), value(r + STRIDE, c)
                    gx = (east - west) * 1000.0 / (2 * STRIDE * dx) if east is not None and west is not None else 0.0
                    gy = (north - south) * 1000.0 / (2 * STRIDE * dy) if north is not None and south is not None else 0.0
                    lat.append(round(la, 4))
                    lon.append(round(tile_lon0 + c / 3600.0, 4))
                    alt.append(v)
                    slope.append(min(2000, round(math.hypot(gx, gy))))
                    aspect.append(round(math.degrees(math.atan2(gx, gy))) % 360)
        print(f"    SRTM {STRIDE * 30} m grid: {len(lat)} samples over the frame")
        return {
            "vintage": f"SRTM 1 arc-second (~30 m), sampled every ~{STRIDE * 30} m",
            "_files": [f"{tile}.hgt.gz" for _, tile in TILES],
            "lat": lat,
            "lon": lon,
            "alt": alt,
            "slope": slope,
            "aspect": aspect,
        }
