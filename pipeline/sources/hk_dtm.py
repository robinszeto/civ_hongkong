"""Land elevation over the Hong Kong map frame: Lands Department 5 m Digital Terrain Model (DTM).

Lands Department / Survey and Mapping Office publishes a territory-wide DTM as one ESRI ASCII grid:

    https://www.landsd.gov.hk/landsd_psi_data/SMO/data/Whole_HK_DTM_5m.zip

The ZIP holds a single ``Whole_HK_DTM_5m.asc`` (302 MB uncompressed): 12,751 × 9,601 cells at 5 m
(~63.8 × 48.0 km), EPSG:2326 (Hong Kong 1980 Grid) eastings/northings, heights in metres above the
Hong Kong Principal Datum, stated accuracy ±5 m. It is a surface model — heights include vegetation and
elevated roads/bridges — so it is the same class of product as SRTM, just authoritative and far denser.
Water and open sea are coded **0**; the header's NODATA value (-9999) is not used in practice.

The hex grid is 500 m, so every 20th cell (100 m) is sampled: ~65 samples per hex, against ~29 from the
150 m SRTM sample this replaces. Cells are transformed from HK 1980 Grid to WGS 84 (core/hk80.py) because
every other source and the map itself are WGS 84 lon/lat. Only land (value > 0) is emitted; sea depth comes
from the GEBCO source. Output is the parallel-array shape the world builder reads: {lat: [], lon: [], alt: []}.

Why the DTM replaced SRTM (docs/TERRAIN_SOURCES.md): a Hong Kong government source, ±5 m rather than
SRTM's ~±16 m, 5 m rather than 30 m cells, and no voids. Verified against the official height of Tai Mo
Shan: the peak reads 958 m (official 957 m).
"""

from __future__ import annotations

import io
import zipfile

from ..core.hk80 import hk80_to_wgs84, wgs84_to_hk80
from ..core.source import Source, SourceInfo

URL = "https://www.landsd.gov.hk/landsd_psi_data/SMO/data/Whole_HK_DTM_5m.zip"
FILE = "Whole_HK_DTM_5m.zip"
MEMBER = "Whole_HK_DTM_5m.asc"
STRIDE = 20  # every 20th 5 m cell = 100 m (~65 samples per 500 m hex)
NODATA = -9999
# sampling window = map frame + a small pad (degrees), the same window the SRTM source used
LAT_S, LAT_N = 22.02, 22.69
LON_W, LON_E = 113.69, 114.64
PAD = 3  # extra raster cells around the window, to absorb the projection's meridian convergence


def read_header(f) -> dict:
    """Parse an ESRI ASCII grid header from an open text stream (keys lower-cased)."""
    hdr = {}
    for _ in range(6):
        line = f.readline().split()
        if len(line) != 2:
            raise ValueError(f"hk_dtm: bad ASCII grid header line {line!r}")
        hdr[line[0].lower()] = float(line[1])
    for key in ("ncols", "nrows", "xllcorner", "yllcorner", "cellsize"):
        if key not in hdr:
            raise ValueError(f"hk_dtm: ASCII grid header lacks {key}")
    return hdr


def window(hdr: dict) -> tuple[int, int, int, int]:
    """(row0, row1, col0, col1) of the raster cells covering the map frame, north row first."""
    cs = hdr["cellsize"]
    x0, y0 = hdr["xllcorner"], hdr["yllcorner"]
    ytop = y0 + hdr["nrows"] * cs
    corners = [(LON_W, LAT_S), (LON_E, LAT_S), (LON_W, LAT_N), (LON_E, LAT_N)]
    en = [wgs84_to_hk80(lon, lat) for lon, lat in corners]
    e_min = min(e for e, _ in en)
    e_max = max(e for e, _ in en)
    n_min = min(n for _, n in en)
    n_max = max(n for _, n in en)
    col0 = max(0, int((e_min - x0) / cs) - PAD)
    col1 = min(int(hdr["ncols"]), int((e_max - x0) / cs) + PAD + 1)
    row0 = max(0, int((ytop - n_max) / cs) - PAD)
    row1 = min(int(hdr["nrows"]), int((ytop - n_min) / cs) + PAD + 1)
    return row0, row1, col0, col1


def read_samples(f, hdr: dict, stride: int = STRIDE) -> tuple[list[float], list[float], list[int]]:
    """Land samples from an open ASCII grid: (lat, lon, alt) over the map frame every `stride` cells.

    Sea and reservoir surfaces are coded 0 and are skipped (depth comes from GEBCO); so is the header's
    NODATA value, which Lands Department does not actually use.
    """
    cs = hdr["cellsize"]
    x0, y0 = hdr["xllcorner"], hdr["yllcorner"]
    ytop = y0 + hdr["nrows"] * cs
    row0, row1, col0, col1 = window(hdr)
    lat: list[float] = []
    lon: list[float] = []
    alt: list[int] = []
    for r in range(row1):
        line = f.readline()
        if r < row0 or (r - row0) % stride:
            continue
        if not line:
            break
        vals = line.split()
        northing = ytop - (r + 0.5) * cs
        for c in range(col0, col1, stride):
            v = int(vals[c])
            if v <= 0 or v == NODATA:  # 0 = sea / reservoir surface
                continue
            easting = x0 + (c + 0.5) * cs
            lo, la = hk80_to_wgs84(easting, northing)
            lat.append(round(la, 4))
            lon.append(round(lo, 4))
            alt.append(v)
    return lat, lon, alt


class HkDtm(Source):
    info = SourceInfo(
        id="hk_dtm",
        title="地政總署 5 米數碼地形模型（DTM）",
        publisher="香港特別行政區政府地政總署測繪處（Lands Department, Survey and Mapping Office），經 data.gov.hk 發布",
        homepage="https://www.landsd.gov.hk/en/spatial-data/open-data.html",
        license="DATA.GOV.HK 使用條款（v1.2）：可作商業及非商業用途，須標明來源、承認政府知識產權並向政府及 "
        "DATA.GOV.HK 署名；資料按「現況」提供",
        description="全港 5 米柵格數碼地形模型（ESRI ASCII grid，12,751 × 9,601 格），坐標為香港 1980 方格網"
        "（EPSG:2326），高程為米（香港主水平基準），標稱精度 ±5 米；含植被高度與部分非地面資訊（架空道路、橋樑）。"
        f"每 {STRIDE} 格取 1（約 100 米網格，每個 500 米六邊形約 65 個採樣點）；格點由 HK80 轉為 WGS 84；"
        "海面與水塘以 0 表示，只取高程 > 0 的陸地格（海洋深度另取自 GEBCO）。每個六邊形的地形"
        "（平原、丘陵、山地、高山）由其內部陸地採樣點的平均高程與起伏（標準差）決定。",
        used_for=["地形（丘陵、山地）", "山體暈渲", "山峰高度"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self) -> dict:
        with zipfile.ZipFile(self.raw_dir / FILE) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".asc")]
            if len(names) != 1:
                raise ValueError(f"hk_dtm: expected one .asc in {FILE}, found {names}")
            with zf.open(names[0]) as raw, io.TextIOWrapper(raw, encoding="ascii") as f:
                lat, lon, alt = read_samples(f, read_header(f))
        print(f"    DTM {STRIDE * 5} m grid: {len(lat)} land samples over the frame")
        return {
            "vintage": f"地政總署 DTM 5 米（全港單一柵格），每 {STRIDE} 格取 1（約 {STRIDE * 5} 米）",
            "_files": [FILE],
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }
