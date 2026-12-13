"""Transport Department's Road Network (2nd generation) centreline attributes: which roads are underground
or on a flyover, and which strategic route they belong to.

The dataset (data.gov.hk, updated monthly) describes HK's whole road network as centreline features. Its
attribute table carries the one thing OpenStreetMap does not carry reliably for a schematic map: the
`ELEVATION` of each centreline — 0 ground level, negative underground (a tunnel), positive on a flyover or
bridge — plus the strategic-route number (`ROUTE_NUM` / `EXIT_NUM`). The map's road geometry and its
motorway/trunk/primary/secondary classes still come from `hk_osm`; this source supplies only the
tunnel/bridge flags that let the builder draw those links as dashed crossings, and is joined to the OSM
roads by street name (English first, Chinese as fallback).

The geometry is deliberately not used: the published KMZ is ~124 MB (doc.kml ~528 MB) and the map's hex
raster does not need a second, unclassed geometry for the same lines. The process step therefore streams
the KML once and keeps, per street name, the elevation range and the strategic routes of its segments —
a few thousand rows instead of the whole file.

Data specification: https://static.data.gov.hk/td/road-network-v2/dataspec/rdnet_dataspec.zip
Dataset page: https://data.gov.hk/en-data/dataset/hk-td-tis_15-road-network-v2
"""

from __future__ import annotations

import re
import zipfile

from ..core.source import Source, SourceInfo

KMZ_URL = "https://static.data.gov.hk/td/road-network-v2/CENTERLINE.kmz"
DATE_URL = "https://static.data.gov.hk/td/road-network-v2/DATA_LAST_UPDATED_DATE.csv"
KMZ_FILE = "CENTERLINE.kmz"
DATE_FILE = "DATA_LAST_UPDATED_DATE.csv"

CHUNK = 8 << 20
# One placemark's attribute table arrives as an HTML table inside a CDATA description block, followed by the
# geometry: <coordinates>lon lat alt …</coordinates> per LineString.
DESC_PAT = re.compile(rb"<description><!\[CDATA\[(.*?)\]\]></description>", re.S)
FIELD_PAT = re.compile(rb"<td>(STREET_ENAME|STREET_CNAME|ELEVATION|ROUTE_NUM)</td>\s*<td>(.*?)</td>", re.S)
COORD_PAT = re.compile(rb"\s*<coordinates>(.*?)</coordinates>", re.S)
# Unnamed streets carry a sentinel name in both languages.
NULLISH = {"", "-", "-99", "–９９", "-９９"}


def _clean(v: bytes) -> str | None:
    s = v.decode("utf-8", "replace").strip()
    if not s or s == "&lt;Null&gt;" or s == "<Null>" or s in NULLISH:
        return None
    return s


def _elev(v: bytes) -> int:
    try:
        return int(round(float(v.decode("utf-8", "replace").strip())))
    except ValueError:
        return 0


class HkTdRoads(Source):
    info = SourceInfo(
        id="hk_td_roads",
        title="運輸處道路網（第二代）中線屬性：隧道／高架標注與策略行車路線",
        publisher="運輸署 Transport Department（data.gov.hk 開放數據）",
        homepage="https://data.gov.hk/en-data/dataset/hk-td-tis_15-road-network-v2",
        license="© 運輸署／data.gov.hk（見 data.gov.hk 使用條款）",
        description="通過 data.gov.hk 提取運輸處「道路網（第二代）」中線屬性表：每條中線的 ELEVATION（0 地面、負值地下"
                    "（隧道）、正值高架／橋樑）與策略行車路線編號（ROUTE_NUM／EXIT_NUM），按街名匯總。地圖的道路線形與"
                    "分級仍取自 OpenStreetMap；本來源只提供隧道／橋樑標注（crossing 級虛線）之用，不使用其幾何。",
        used_for=["道路隧道／橋樑標注（infrastructure 的 crossing 級）"],
    )

    # --- fetch ---------------------------------------------------------------------------------

    def fetch(self, force: bool = False) -> None:
        self.download(KMZ_URL, KMZ_FILE, force=force, timeout=3600, expect_binary=True)
        self.download(DATE_URL, DATE_FILE, force=force)

    # --- process -------------------------------------------------------------------------------

    def process(self) -> dict:
        kmz = self.raw_dir / KMZ_FILE
        if not kmz.exists():
            raise FileNotFoundError("hk_td_roads: CENTERLINE.kmz not cached – run: uv run python -m pipeline fetch hk_td_roads")
        date = None
        date_path = self.raw_dir / DATE_FILE
        if date_path.exists():
            lines = date_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            date = lines[-1].strip() if lines else None

        # Stream the (huge) KML once: attribute tables for every segment, plus the geometry of the
        # elevated ones (tunnels and flyovers) so the builder can dash exactly those stretches. The scan
        # splits on </Placemark> so a segment's description and its <coordinates> stay together even
        # when a chunk boundary falls inside them.
        names: dict[tuple, dict] = {}
        elevated: list[dict] = []
        n_seg = n_neg = n_pos = 0

        def handle(placemark: bytes) -> None:
            nonlocal n_seg, n_neg, n_pos
            m = DESC_PAT.search(placemark)
            if not m:
                return
            fields: dict[str, str | None] = {}
            for key, val in FIELD_PAT.findall(m.group(1)):
                fields[key.decode()] = val
            ename = _clean(fields.get("STREET_ENAME", b""))
            cname = _clean(fields.get("STREET_CNAME", b""))
            elev = _elev(fields.get("ELEVATION", b"0"))
            route = _clean(fields.get("ROUTE_NUM", b""))
            n_seg += 1
            if elev < 0:
                n_neg += 1
            elif elev > 0:
                n_pos += 1
            if elev != 0 and ename is not None:
                pts: list[list] = []
                for cm in COORD_PAT.finditer(placemark):
                    for q in cm.group(1).split():
                        parts = q.split(b",")
                        if len(parts) >= 2:
                            pts.append([round(float(parts[0]), 5), round(float(parts[1]), 5)])
                if len(pts) >= 2:
                    elevated.append({"ename": ename, "cname": cname, "elev": elev, "route": route, "line": pts})
            if ename is None:
                return
            key = (ename.casefold(), (cname or "").casefold())
            rec = names.get(key)
            if rec is None:
                names[key] = rec = {"ename": ename, "cname": cname, "lo": elev, "hi": elev,
                                    "n": 0, "nneg": 0, "npos": 0, "routes": set()}
            rec["lo"] = min(rec["lo"], elev)
            rec["hi"] = max(rec["hi"], elev)
            rec["n"] += 1
            if elev < 0:
                rec["nneg"] += 1
            elif elev > 0:
                rec["npos"] += 1
            if route:
                rec["routes"].add(route)

        with zipfile.ZipFile(kmz) as zf:
            with zf.open("doc.kml") as f:
                buf = b""
                while True:
                    chunk = f.read(CHUNK)
                    if not chunk:
                        break
                    buf += chunk
                    parts = buf.split(b"</Placemark>")
                    buf = parts.pop()
                    for p in parts:
                        handle(p)
                if buf:
                    handle(buf)

        out = []
        for (ek, zk), rec in sorted(names.items(), key=lambda kv: kv[0][0]):
            out.append({"ename": rec["ename"], "cname": rec["cname"], "lo": rec["lo"], "hi": rec["hi"],
                        "n": rec["n"], "nneg": rec["nneg"], "npos": rec["npos"], "routes": sorted(rec["routes"])})
        print(f"    {n_seg} centreline segments, {len(out)} street names; "
              f"underground {n_neg}, flyover/bridge {n_pos}, {len(elevated)} elevated segments kept with geometry")
        return {
            "vintage": f"Transport Department Road Network (2nd generation) CENTERLINE"
                       + (f", updated {date}" if date else ""),
            "_files": [KMZ_FILE, DATE_FILE],
            "names": out,
            "elevated": elevated,
            "stats": {"segments": n_seg, "tunnel_segments": n_neg, "flyover_segments": n_pos, "names": len(out),
                      "elevated_kept": len(elevated)},
        }