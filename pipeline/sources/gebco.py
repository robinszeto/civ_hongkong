"""Sea depth over the Hong Kong map frame: GEBCO 15 arc-second global grid (subset service).

GEBCO (General Bathymetric Chart of the Oceans) publishes a global 15 arc-second relief grid that includes
bathymetry on land and sea. Their subsetting app exposes a small JSON queue API, used here to ask for just
the map frame instead of the ~7 GB global netCDF:

    POST https://download.gebco.net/api/queue                 → {"basketId": …}
    GET  https://download.gebco.net/api/queue/status/<id>     → {"status": "new" | "processing" | "finished"}
    GET  https://download.gebco.net/api/queue/download/<id>   → ZIP (ASCII grid + .prj + documentation)

The ASCII grid is an ESRI ASCII raster at 0.0041666° (15 arc-seconds ≈ 450 m), 1.15° × 0.8° over the frame
(276 × 192 cells) — four times finer than the ETOPO1 1 arc-minute sample this replaces, which matters for a
500 m hex: the old file gave one sample every ~1.8 km, i.e. one sample per three or four hexes along a coast.

Every value is kept (land too): the world builder uses the sea samples for depth and the land samples only
as a fallback where the DTM has no data, and its water/land heuristics compare the sea cells with the land
cells per hex. Output is the parallel-array shape the world builder reads: {lat: [], lon: [], alt: []}.
"""

from __future__ import annotations

import io
import json
import time
import zipfile
from datetime import datetime, timezone

from ..core import fetch
from ..core.source import Source, SourceInfo

GRIDS = "https://download.gebco.net/api/grids"
QUEUE = "https://download.gebco.net/api/queue"
STATUS = "https://download.gebco.net/api/queue/status/"
DOWNLOAD = "https://download.gebco.net/api/queue/download/"
GRID_ID = 1  # GEBCO 2026 global 15" grid (id validated against /api/grids at fetch time)
LAYER_BATHYMETRY = 1
FORMAT_ASCII = 3
FILE = "gebco_2026_hk.zip"
GRID_FILE = "grid.json"  # the grid metadata seen at fetch time, for the vintage string
POLL_SECONDS = 3
POLL_TIMEOUT = 900
# sampling window = map frame + a pad (degrees); one request, one grid
LAT_S, LAT_N = 21.95, 22.75
LON_W, LON_E = 113.6, 114.75


def read_grid(f) -> tuple[list[float], list[float], list[int]]:
    """(lat, lon, alt) from an open GEBCO ESRI ASCII grid, NODATA dropped."""
    hdr = {}
    for _ in range(6):
        key, value = f.readline().split()
        hdr[key.lower()] = float(value)
    cs = hdr["cellsize"]
    ncols, nrows = int(hdr["ncols"]), int(hdr["nrows"])
    x0, y0 = hdr["xllcorner"], hdr["yllcorner"]
    nodata = int(hdr.get("nodata_value", -32767))
    lat: list[float] = []
    lon: list[float] = []
    alt: list[int] = []
    for r in range(nrows):
        vals = f.readline().split()
        if len(vals) != ncols:
            raise ValueError(f"gebco: row {r} has {len(vals)} values, expected {ncols}")
        la = round(y0 + (nrows - r - 0.5) * cs, 4)
        for c, v in enumerate(vals):
            value = int(v)
            if value == nodata:
                continue
            lat.append(la)
            lon.append(round(x0 + (c + 0.5) * cs, 4))
            alt.append(value)
    return lat, lon, alt


class Gebco(Source):
    info = SourceInfo(
        id="gebco",
        title="GEBCO 2026 全球地形（15 角秒，海洋深度）",
        publisher="GEBCO Compilation Group（General Bathymetric Chart of the Oceans，由國際海道測量組織 IHO "
        "與政府間海洋學委員會 IOC 共同主持）；經 download.gebco.net 子集服務取得",
        homepage="https://www.gebco.net/",
        license="GEBCO 使用條款：可自由使用，須註明出處（GEBCO Compilation Group）",
        description="GEBCO 全球 15 角秒（約 450 米）地形／水深柵格的地圖框架子集（113.6–114.75°E、"
        "21.95–22.75°N，共 276 × 192 格），取原生分辨率。海洋六邊形的水深（負值採樣平均）、"
        "近岸／遠海著色與水域判定用此數據；陸地高程以地政總署 DTM 為準，本數據的陸地採樣只在 DTM "
        "無覆蓋處作補充。",
        used_for=["海洋水深", "近岸／遠海著色"],
    )

    def fetch(self, force: bool = False) -> None:
        if (self.raw_dir / FILE).exists() and not force:
            return
        grid = self._grid()
        payload = {
            "id": "0",
            "email": None,
            "submission_date": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
            "processing_status": "new",
            "items": [
                {
                    "id": 0,
                    "grid_id": GRID_ID,
                    "data_source_ids": [LAYER_BATHYMETRY],
                    "formats": [FORMAT_ASCII],
                    "left": LON_W,
                    "right": LON_E,
                    "top": LAT_N,
                    "bottom": LAT_S,
                }
            ],
        }
        reply = fetch.request_json(QUEUE, payload)
        basket = reply.get("basketId")
        if not basket:
            raise RuntimeError(f"gebco: queue did not return a basketId: {reply}")
        print(f"      GEBCO subset queued: {basket}")
        deadline = time.time() + POLL_TIMEOUT
        while True:
            status = fetch.request_json(STATUS + basket, timeout=60).get("status")
            if status == "finished":
                break
            if status not in ("new", "processing"):
                raise RuntimeError(f"gebco: subset {basket} failed ({status})")
            if time.time() > deadline:
                raise TimeoutError(f"gebco: subset {basket} still {status} after {POLL_TIMEOUT}s")
            time.sleep(POLL_SECONDS)
        self.download(DOWNLOAD + basket, FILE, force=True, expect_binary=True)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        (self.raw_dir / GRID_FILE).write_text(json.dumps(grid, indent=2), encoding="utf-8")

    def _grid(self) -> dict:
        grids = fetch.request_json(GRIDS, timeout=60)
        grid = next((g for g in grids if g.get("id") == GRID_ID), None)
        if grid is None:
            raise RuntimeError(f"gebco: grid id {GRID_ID} not offered by {GRIDS}")
        name = grid.get("name", "")
        if "gebco" not in name.lower():
            raise RuntimeError(f"gebco: grid id {GRID_ID} is {name!r}, not a GEBCO grid")
        return grid

    def process(self) -> dict:
        with zipfile.ZipFile(self.raw_dir / FILE) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".asc")]
            if len(names) != 1:
                raise ValueError(f"gebco: expected one .asc in {FILE}, found {names}")
            with zf.open(names[0]) as raw, io.TextIOWrapper(raw, encoding="ascii") as f:
                lat, lon, alt = read_grid(f)
        print(f"    GEBCO 15 arc-second: {len(lat)} samples over the frame")
        vintage = "GEBCO 15 角秒"
        meta = self.raw_dir / GRID_FILE
        if meta.exists():
            try:
                grid = json.loads(meta.read_text(encoding="utf-8"))
                label = grid.get("group_name") or grid.get("name") or "GEBCO"
                vintage = f"{label}（15 角秒）"
            except (OSError, ValueError):
                pass
        return {
            "vintage": f"{vintage}，原生分辨率（約 450 米）",
            "_files": [FILE],
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }
