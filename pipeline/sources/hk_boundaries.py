"""District boundaries of Hong Kong's 18 District Council districts (Home Affairs Department open data).

The Home Affairs Department publishes the official district boundary file as GeoJSON-style JSON:

    https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json

Each of the 18 features carries the official one-letter district code (地區號碼, the same codes C&SD uses in
its statistical tables), the English name ("Yuen Long District"), the Chinese name (元朗區) and the boundary
polygon(s). Coordinates are as published (WGS-84 assumed; no transformation applied — at a 500 m hex grid any
datum difference is negligible). The file is downloaded as-is; vertices are thinned to ~200 m (the hex grid is
500 m, so detail finer than that cannot be drawn) and rounded to ~1 m.

The 18 polygons are the map's only administrative boundaries: they give the territory, the 18 districts (both
the map's states and its banner cities) and the land border with the mainland (where a district polygon meets
foreign land). No other tier (no counties) is published in an open machine-readable file, so the map has none.
"""

from __future__ import annotations

import json

from ..core import hk
from ..core.geo import geojson_rings, load_geojson, thin_ring
from ..core.source import Source, SourceInfo

URL = "https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json"
FILE = "hksar_18_district_boundary.json"
TOL_DEG = 0.002  # vertex thinning, degrees (~200 m)


class HkBoundaries(Source):
    info = SourceInfo(
        id="hk_boundaries",
        title="香港區議會分區邊界（民政事務總署開放數據）",
        publisher="香港特別行政區政府民政事務總署（Home Affairs Department）",
        homepage="https://www.had.gov.hk/",
        license="香港特別行政區政府開放數據（https://data.gov.hk，資料一覽「區界」）",
        description="民政事務總署公布的 18 個區議會分區邊界（GeoJSON），附官方區議會分區代號（A–T，與政府統計處統計表所用代號一致）、"
        "中英文名稱。邊界即地圖上的行政邊界：territory 輪廓、18 區（同時是地圖的『省份』著色分區與城市旗標）以及與內地的陸路邊境。"
        "座標為檔案原發布座標（按 WGS-84 理解，未作轉換）；頂點稀釋至約 200 米。",
        used_for=["territory 與分區輪廓", "分區著色", "陸路邊境", "經緯度→分區查找"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force)

    def process(self) -> dict:
        feats = load_geojson(self.raw_dir / FILE)
        districts = []
        for f in feats:
            p = f.get("properties") or {}
            code = str(p.get("地區號碼") or "").strip()
            name_en_file = str(p.get("District") or "").strip()
            name_zh_file = str(p.get("地區") or "").strip()
            if code not in hk.DISTRICTS:
                raise ValueError(f"hk_boundaries: unexpected district code {code!r} in the HAD file")
            geom = f.get("geometry")
            if not geom:
                # GeoJSON allows a null geometry (placeholder row); the codes check below fails loudly
                # if a whole district is missing, so skipping here keeps the crash message clear.
                print(f"      note: district {code!r} has no geometry; skipped")
                continue
            rings = [thin_ring(r, TOL_DEG) for r in geojson_rings(geom)]
            districts.append({"code": code, "name_en_file": name_en_file, "name_zh_file": name_zh_file, "rings": rings})
        got = sorted(d["code"] for d in districts)
        if got != hk.codes():
            raise ValueError(f"hk_boundaries: file has districts {got}, expected {hk.codes()}")
        print(f"    {len(districts)} district boundaries, codes A–T verified against core/hk.py")
        return {
            "vintage": "民政事務總署「區界」開放數據檔案（下載日期見 manifest）",
            "_files": [FILE],
            "crs": "WGS-84 lon/lat（按發布原樣，未作轉換）",
            "districts": districts,
        }