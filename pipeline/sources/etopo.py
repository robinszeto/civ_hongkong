"""ETOPO1 bathymetry for the Hong Kong map frame (NOAA ERDDAP).

SRTM (the `srtm` source) is a land DEM — over the sea it carries ~0 or void values — so ocean depth comes
from ETOPO1 (1 arc-minute) via NOAA ERDDAP, sampled at its native 1 arc-minute over the map frame:

    https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv?altitude[(21.95:1:22.75)][(113.6:1:114.75)]

The world builder uses the below-sea-level samples for water-hex depth (ocean/coast shading) and the
above-sea-level ones only where SRTM has no coverage. Interim shape (same as chinaciv's etopo): parallel
arrays {lat: [], lon: [], alt: []}.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo

STRIDE = 1  # arc-minutes (native resolution)
LAT, LON = (21.95, 22.75), (113.6, 114.75)  # map frame + pad
URL = (
    "https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv"
    f"?altitude%5B({LAT[0]}):{STRIDE}:({LAT[1]})%5D%5B({LON[0]}):{STRIDE}:({LON[1]})%5D"
)
FILE = f"etopo_lat{LAT[0]}_{LAT[1]}_lon{LON[0]}_{LON[1]}.csv"


class Etopo(Source):
    info = SourceInfo(
        id="etopo",
        title="ETOPO1 全球地形起伏模型（海洋深度）",
        publisher="美國國家海洋和大氣管理局國家環境信息中心（NOAA NCEI，經 ERDDAP 提供）",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="公有領域（美國政府作品）",
        description="ETOPO1（1 角分）海洋水深與陸地高程，取地圖框架（含維多利亞港、LP 等周邊水域）原生分辨率採樣。"
        "陸地高程以 SRTM 30 米為準（srtm 數據源），本數據用於海洋六邊形的深度（海洋、近岸著色）及 SRTM 無覆蓋處的補充。",
        used_for=["海洋水深", "近岸/遠海著色"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        lat, lon, alt = [], [], []
        with open(self.raw_dir / FILE, newline="") as f:
            rows = csv.reader(f)
            next(rows), next(rows)  # header + units
            for la, lo, al in rows:
                if al == "NaN":
                    continue
                lat.append(round(float(la), 4))
                lon.append(round(float(lo), 4))
                alt.append(int(float(al)))
        print(f"    ETOPO1 1 arc-min: {len(lat)} samples over the frame")
        return {
            "vintage": "ETOPO1, 1 arc-minute",
            "_files": [FILE],
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }