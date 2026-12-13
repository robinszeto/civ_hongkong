"""Neighbouring land around Hong Kong from Natural Earth 1:10m (the mainland coasts at the frame edges).

Hong Kong's own outline never comes from here: it is hk_boundaries (Home Affairs Department). Natural Earth
gives the rest of the world inside the map frame — in practice the mainland (Guangdong) coast north, east and
west of the border, drawn as foreign land (the map's fog/foreign treatment). The standard (non-political)
countries file is used; the HKG feature is dropped so the HAD districts tile seamlessly against it. Rivers
and lakes are NOT taken from Natural Earth (1:10m is far too coarse at Hong Kong's scale; hk_osm carries the
territory's rivers and reservoirs).

Pinned to a release tag so the content (and sha256) cannot change under the same URL.
"""

from __future__ import annotations

from ..core.geo import bbox_intersects, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

TAG = "v5.1.2"
BASE = f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson"
# The map frame (core/geo.py: lon 113.71–114.61°E, lat 22.04–22.67°N) plus a pad, so neighbouring coasts
# reach past the frame edges.
BBOX = (113.4, 21.8, 114.9, 22.9)
DROP_A3 = {"HKG"}  # drawn from hk_boundaries; NE's China polygon does not cover it


class NaturalEarth(Source):
    info = SourceInfo(
        id="natural_earth",
        title="Natural Earth 1:10m（鄰地／內地海岸）",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="公有領域",
        description="地圖框架內的鄰地陸地（實際上即邊境以北及後海灣、LP 以西的內地海岸），以「境外」霧化顯示。"
        "香港本地輪廓不取自此處，而取自民政事務總署的區界檔案（見 hk_boundaries）。河流與湖泊亦不取自 Natural Earth"
        "（1:10m 比例在本區域過於稀疏），而取自 hk_osm（OpenStreetMap）。文件固定為 natural-earth-vector "
        f"{TAG} 版本。",
        used_for=["境外陸地（內地海岸，霧化顯示）"],
    )

    FILES = ["ne_10m_admin_0_countries"]

    def _path(self, name):
        return f"{TAG}/{name}.geojson"

    def fetch(self, force=False):
        for name in self.FILES:
            self.download(f"{BASE}/{name}.geojson", self._path(name), force=force)

    def _features(self, name):
        return load_geojson(self.raw_dir / self._path(name))

    def process(self):
        countries = []
        for f in self._features("ne_10m_admin_0_countries"):
            p = f["properties"]
            a3 = p.get("ADM0_A3") or p.get("SOV_A3")
            if a3 in DROP_A3:
                continue
            rings = [r for r in geojson_rings(f["geometry"]) if bbox_intersects(r, BBOX)]
            if rings:
                countries.append({"name": p.get("ADMIN") or p.get("NAME"), "a3": a3, "rings": rings})
        print(f"    {len(countries)} neighbouring land features in the frame")
        return {
            "vintage": f"Natural Earth {TAG} (1:10m)",
            "_files": [self._path(n) for n in self.FILES],
            "countries": countries,
        }