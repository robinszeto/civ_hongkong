"""Tile improvements (Hong Kong): rail, roads, the airport and the principal port sites (docs/HK_PLAN.md §5.5).

Rail and roads are rasterised onto hex links (no polylines), exactly as in chinaciv: lines from hk_osm
(OpenStreetMap via Overpass, already clipped to the 18 districts and deduplicated) are sampled onto cells,
straightened, expanded through hex walks and emitted as [a, b, class/tier, name] links between neighbouring
cells; at least one end must be HK land and neither end foreign. Sampling is every 0.25 km (the hex grid is
0.5 km — chinaciv sampled 4 km lines for its 25 km hexes).

Road classes (index order = priority on a shared link pair): motorway, trunk, primary, secondary.
Rail tiers: 0 heavy rail (MTR heavy rail, East Rail, West Rail), 1 light rail (incl. the airport APM),
2 tram (Hong Kong Tramways).

A line that runs over the water between land (harbour tunnels and bridges — the Tuen Mun – Chek Lap Kok
Tunnel, the Hong Kong–Zhuhai–Macao Bridge link road, the harbour-crossing rail tunnels: hexes whose two
ends are both water) is emitted as the extra "crossing" class/tier, water-water links included, so the line
spans the water: the map draws those links dashed, as crossings, rather than as paved surface road. A
coastal road that only grazes a seaward hex centre at its end stays a surface road.

Sites: one airport — Hong Kong International Airport (runway geometry from hk_osm; the Airport Authority's
official traffic statistics are not available as an open file, so passenger figures are null with a note,
never 0). Ports: the landuse=port areas OSM carries inside HK (Kwai Tsing's container terminals and public
cargo working areas); throughput figures are null with a note (no open official aggregate).
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from .locate import Locator

REQUIRES = ["_world", "hk_osm", "hk_td_roads", "cities.json"]
PRODUCES = ["infrastructure.json"]

VERSION = 1
SAMPLE_KM = 0.25
SITE_RINGS = 2

ROAD_CLASSES = [
    {"id": "motorway", "name": "高速公路"},
    {"id": "trunk", "name": "主幹路"},
    {"id": "primary", "name": "主要道路"},
    {"id": "secondary", "name": "次要道路"},
    {"id": "crossing", "name": "隧道／橋樑（虛線示意）"},
]
RAIL_TIERS = [
    {"id": "heavy_rail", "name": "重型鐵路（港鐵、東鐵、西鐵）"},
    {"id": "light_rail", "name": "輕鐵（含機場 APM）"},
    {"id": "tram", "name": "電車"},
    {"id": "crossing", "name": "隧道／橋樑（虛線示意）"},
]
ROAD_CROSSING = len(ROAD_CLASSES) - 1
RAIL_CROSSING = len(RAIL_TIERS) - 1
AIRPORT = {
    "id": "HKG",
    "name": "香港國際機場",
    "name_en": "Hong Kong International Airport",
    "hub": "L",  # editorial: HKIA has handled more than 10 million passengers every year since the 1990s; the
    # AAHK traffic statistics are not available as an open file, so the figure itself stays null (see NOTES).
    "lon": None,   # filled from the OSM runway geometry at build time
    "lat": None,
}
PORT_TYPE = "coastal"

RULES = {
    "roads": "OpenStreetMap 的 highway=motorway／trunk／primary／secondary 線形（Overpass 提取，裁剪到 18 區邊界，"
             "0.4 km 簡化），柵格化到六邊形相鄰連線；同一連線各級別取最高級別，六角網格自然合併平行重複線。"
             "隧道／橋樑連線以「隧道／橋樑」級虛線示意：識別依據為運輸處道路網（第二代）中線之 ELEVATION（負＝地下、"
             "正＝高架橋）按街名對應，或橫跨水面聯絡兩陸者；僅擦過海岸六角 centre 的道路仍為路面道路。僅作地圖示意。",
    "rail": "OpenStreetMap 的鐵路線形，分三級：重型鐵路（railway=rail）、輕鐵（railway=light_rail，含機場自動旅客捷運系統 APM）、"
            "電車（railway=tram）；已排除 service／disused 線路。海底隧道與橋樑連線以「隧道／橋樑」級虛線示意。僅作地圖示意。",
    "airports": "香港僅有一座民用機場（赤鱲角），跑道線形取自 OpenStreetMap；客運吞吐量留空（見 notes）。",
    "ports": "OpenStreetMap 暫無香港的 landuse=port 用地面（way 與 relation 兩種查詢皆無結果；貨櫃碼頭沒有標成此類用地面），"
             "本版不顯示港口數置；吞吐量留空（見 notes）。",
}
NOTES = {
    "airports": "機場管理局（AAHK）的客運統計沒有開放檔案下載，本版不顯示旅客吞吐量（null，非 0）；樞紐分級 L 為本項目按公開事實的編輯判斷（HKIA 每年客運量均超過一千萬人次）。詳見 AAHK 年報。",
    "ports": "貨櫃碼頭吞吐量由各碼頭經營公司自行公布，沒有官方的開放彙總檔案，本版不顯示吞吐量（null，非 0）；"
             "港口數置亦因 OpenStreetMap 沒有對應用地面而不顯示（null，非 0）。",
}


# ------------------------------------------------------------------ hex line machinery (as chinaciv's)


def _axial(grid: HexGrid, index: int) -> tuple[int, int]:
    col, row = grid.col_row(index)
    q = col - (row - (row & 1)) // 2
    return q, row


def _from_axial(grid: HexGrid, q: int, r: int) -> int:
    col = q + (r - (r & 1)) // 2
    if 0 <= col < grid.cols and 0 <= r < grid.rows:
        return grid.index(col, r)
    return -1


def hex_distance(grid: HexGrid, a: int, b: int) -> int:
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    return (abs(q1 - q2) + abs(r1 - r2) + abs((q1 + r1) - (q2 + r2))) // 2


def hex_walk(grid: HexGrid, a: int, b: int) -> list[int]:
    """Cells on the hex line from a to b, both included (cube lerp with a tiny nudge to break ties)."""
    n = hex_distance(grid, a, b)
    if n <= 1:
        return [a, b] if a != b else [a]
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    out = []
    for i in range(n + 1):
        t = i / n
        x = q1 + (q2 - q1) * t + 1e-6
        z = r1 + (r2 - r1) * t + 1e-6
        y = -x - z
        rx, ry, rz = round(x), round(y), round(z)
        dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
        if dx > dy and dx > dz:
            rx = -ry - rz
        elif dy <= dz:
            rz = -rx - ry
        c = _from_axial(grid, rx, rz)
        if c >= 0 and (not out or out[-1] != c):
            out.append(c)
    return out


def sample_cells(grid: HexGrid, pts: list, keep=None) -> list[list[int]]:
    """Runs of distinct consecutive cells along a projected line, sampled every SAMPLE_KM."""
    runs, run = [], []

    def add(x, y):
        nonlocal run
        c = grid.cell_at(x, y)
        if c < 0 or (keep is not None and not keep(c)):
            if len(run) > 1:
                runs.append(run)
            run = []
            return
        if not run or run[-1] != c:
            run.append(c)

    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / SAMPLE_KM))
        for i in range(steps):
            t = i / steps
            add(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    if pts:
        add(*pts[-1])
    if len(run) > 1:
        runs.append(run)
    return runs


def straighten(grid: HexGrid, run: list[int]) -> list[int]:
    out = []
    for c in run:
        while len(out) >= 2 and c in grid.neighbours(out[-2]):
            out.pop()
        if not out or out[-1] != c:
            out.append(c)
    return out


def links_of(grid: HexGrid, run: list[int]) -> list[tuple[int, int]]:
    out = []
    run = straighten(grid, [c for path in ([run[0]], *(hex_walk(grid, a, b)[1:] for a, b in zip(run, run[1:])))
                            for c in path])
    for a, b in zip(run, run[1:]):
        path = hex_walk(grid, a, b)
        for u, v in zip(path, path[1:]):
            if u != v:
                out.append((u, v) if u < v else (v, u))
    return out


FOREIGN = -2


def rasterise(grid: HexGrid, proj, owner: list[int], features, cls_of_feature, label_of_feature, name_key,
              crossing_cls: int | None = None, cross_of_feature=None):
    """Links [a, b, class, name] for a family of lines; lower class wins per pair, names of the winning class
    are counted and the best (by name_key) is kept.

    `crossing_cls`: a line that runs over the water between land (harbour tunnels and bridges — the Tuen Mun –
    Chek Lap Kok Tunnel, the Hong Kong–Zhuhai–Macao Bridge link road, the harbour-crossing rail tunnels: hexes
    whose two ends are both water), or one `cross_of_feature` flags as a tunnel / flyover (the Transport
    Department's ELEVATION tag, joined by street name), is emitted as that class, and its water-water links
    are kept so the line spans the water; the map draws those links dashed. Surface lines keep the old rule:
    a link needs at least one land end, and never wins against a surface class."""
    n = len(owner)
    best: dict[tuple[int, int], int] = {}
    names: dict[tuple[int, int], Counter] = defaultdict(Counter)

    def keep(c):
        return owner[c] != FOREIGN

    for f in features:
        cls = cls_of_feature(f)
        if cls is None:
            continue
        name = label_of_feature(f)
        pts = [proj(lon, lat) for lon, lat in f["line"]]
        runs = sample_cells(grid, pts, keep)
        is_cross = bool(cross_of_feature(f)) if crossing_cls is not None and cross_of_feature else False
        for run in runs:
            links = links_of(grid, run)
            # A crossing (tunnel, bridge, causeway) runs over the water between land: the line has links
            # whose two ends are both water. A coastal road that only grazes a seaward hex centre at its
            # end has no such link and stays a surface road.
            if crossing_cls is not None and not is_cross:
                is_cross = any(owner[a] < 0 and owner[b] < 0 for a, b in links)
            for a, b in links:
                if not (0 <= a < n and 0 <= b < n):
                    continue
                if owner[a] == FOREIGN or owner[b] == FOREIGN:
                    continue
                if is_cross:
                    c = crossing_cls
                else:
                    if owner[a] < 0 and owner[b] < 0:
                        continue
                    c = cls
                cur = best.get((a, b))
                if cur is None or c < cur:
                    best[(a, b)] = c
                    names[(a, b)].clear()
                    cur = c
                if c == cur and name:
                    names[(a, b)][name] += 1
    out = []
    for (a, b), cls in sorted(best.items()):
        cnt = names.get((a, b))
        out.append([a, b, cls, min(cnt, key=lambda k: name_key(k, cnt)) if cnt else None])
    return out


def _clean(s):
    s = (s or "").strip() if isinstance(s, str) else None
    return s or None


def _norm_en(s):
    """Join key for English street names: case-folded, whitespace-collapsed."""
    return re.sub(r"\s+", " ", (s or "").strip().casefold())


def _norm_zh(s):
    """Join key for Chinese street names: the CJK characters only (punctuation and spaces differ between
    sources: 屯門－赤鱲角隧道 vs 屯門赤鱲角隧道)."""
    return "".join(re.findall(r"[㐀-鿿]", s or ""))


def _name_keys(f):
    """(zh key, en key) of an OSM road feature. OSM carries the two languages joined in `name`
    ("長青隧道 Cheung Tsing Tunnel") and leaves `name:en` empty, so split the pair."""
    raw = f.get("name") or ""
    en = (f.get("name_en") or "").strip() or re.sub(r"\s+", " ", re.sub(r"[㐀-鿿]", " ", raw)).strip()
    return _norm_zh(raw), _norm_en(en)


def road_crossing_fn(td):
    """hk_td_roads names → predicate on an OSM road feature: True when most of the Transport Department's
    centreline segments for that street are underground (tunnel) or on a flyover/bridge (ELEVATION != 0), so
    the OSM way sharing the name is that tunnel / bridge and not a surface street with one raised section.
    Joined on the English name first, the Chinese name as fallback."""
    by_en: dict[str, dict] = {}
    by_zh: dict[str, dict] = {}
    for rec in (td or {}).get("names") or []:
        e, z = _norm_en(rec.get("ename")), _norm_zh(rec.get("cname"))
        if e:
            by_en.setdefault(e, rec)
        if z:
            by_zh.setdefault(z, rec)

    def fn(f):
        zh, en = _name_keys(f)
        rec = (by_en.get(en) if en else None) or (by_zh.get(zh) if zh else None)
        if not rec or not rec.get("n"):
            return False
        return (rec.get("nneg", 0) + rec.get("npos", 0)) * 2 >= rec["n"]

    return fn


def road_label(f: dict):
    return _clean(f.get("ref")) or _clean(f.get("name"))


def build() -> None:
    world = load_interim("_world")
    osm = load_interim("hk_osm")
    td = load_interim("hk_td_roads")
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    loc = Locator(world)

    class_idx = {c["id"]: i for i, c in enumerate(ROAD_CLASSES)}
    roads = rasterise(grid, proj, owner, osm.get("roads") or [],
                      lambda f: class_idx.get(f.get("class")), road_label,
                      lambda k, cnt: (-cnt[k], len(k), k), crossing_cls=ROAD_CROSSING,
                      cross_of_feature=road_crossing_fn(td))
    rail_feats = [dict(f, _tier=f.get("tier", 0)) for f in osm.get("rail") or []]
    rail = rasterise(grid, proj, owner, rail_feats,
                     lambda f: f.get("_tier", 0), lambda f: _clean(f.get("name")),
                     lambda k, cnt: (-cnt[k], len(k), k), crossing_cls=RAIL_CROSSING)

    # --- airport: HKIA, position from the OSM runway geometry ------------------------------------------
    runway_pts = [p for rw in osm.get("runways") or [] for p in rw["line"]]
    if runway_pts:
        alo = sum(p[0] for p in runway_pts) / len(runway_pts)
        ala = sum(p[1] for p in runway_pts) / len(runway_pts)
    else:
        alo, ala = 113.9185, 22.3117  # fallback: Chek Lap Kok (well-known)
    x, y, cell = loc.place(alo, ala, rings=SITE_RINGS)
    airport = None
    if cell >= 0:
        xs, ys = loc.settle(x, y, cell)
        airport = {
            "id": AIRPORT["id"], "name": AIRPORT["name"], "name_en": AIRPORT["name_en"],
            "city": None, "hub": AIRPORT["hub"],
            "passengers": None, "passengers_prev": None, "cargo_t": None, "movements": None,
            "year": None, "rank": 1,
            "x": xs, "y": ys, "cell": cell, "county": None, "cbsa": loc.city_of(cell), "state": loc.state_of(cell),
        }

    # --- ports: OSM landuse=port areas -------------------------------------------------------------------
    ports = []
    for i, p in enumerate(sorted(osm.get("ports") or [], key=lambda p: -(p.get("area_km2") or 0)), 1):
        rings = p.get("rings") or []
        if not rings:
            continue
        pts = [q for r in rings for q in r]
        cx = sum(q[0] for q in pts) / len(pts)
        cy = sum(q[1] for q in pts) / len(pts)
        x, y, cell = loc.place(cx, cy, rings=SITE_RINGS)
        if cell < 0:
            continue
        xs, ys = loc.settle(x, y, cell)
        name = _clean(p.get("name")) or _clean(p.get("name_en"))
        ports.append({
            "id": f"port-{i}", "name": name, "label": name, "type": PORT_TYPE, "rank": i,
            "cargo_t": None, "foreign_t": None, "teu": None, "year": None,
            "x": xs, "y": ys, "cell": cell, "county": None, "cbsa": loc.city_of(cell), "state": loc.state_of(cell),
        })

    # vintage lives in the interim wrapper, not in the payload load_interim() returns
    osm_vintage = load_interim_payload("hk_osm").get("vintage")
    vintage = {"roads": osm_vintage, "rail": osm_vintage,
               "ports": "OpenStreetMap landuse=port（Overpass 提取）",
               "airports": "OpenStreetMap 跑道線形；機場數置",
               "crossings": load_interim_payload("hk_td_roads").get("vintage")}
    write_web("infrastructure.json", {
        "version": VERSION,
        "vintage": vintage,
        "sources": ["hk_osm", "hk_td_roads"],
        "rules": RULES,
        "notes": NOTES,
        "units": {"passengers": "人次", "cargo_t": "噸", "teu": "標準箱（TEU）", "movements": "架次"},
        "road_classes": ROAD_CLASSES,
        "rail_tiers": RAIL_TIERS,
        "hubs": {},
        "port_types": {"coastal": "海岸港口／貨櫃碼頭"},
        "roads": roads,
        "rail": rail,
        "ports": ports,
        "airports": [airport] if airport else [],
    })
    print(f"    roads {len(roads)} links, rail {len(rail)} links, {len(ports)} ports, "
          f"airport {'HKG' if airport else 'missing'}")


def check(web_dir: Path) -> list[tuple[str, str]]:
    import json

    out: list[tuple[str, str]] = []
    p = Path(web_dir) / "infrastructure.json"
    if not p.exists():
        return [("NOTE", "infrastructure.json missing (run: uv run python -m pipeline build infrastructure)")]
    infra = json.loads(p.read_text())
    if not infra.get("rail"):
        out.append(("FAIL", "infrastructure.json has no rail links (MTR missing?)"))
    else:
        out.append(("PASS", f"rail: {len(infra['rail'])} links in {len(infra['rail_tiers'])} tiers"))
    if not infra.get("roads"):
        out.append(("WARN", "infrastructure.json has no road links"))
    else:
        out.append(("PASS", f"roads: {len(infra['roads'])} links"))
    if not infra.get("airports"):
        out.append(("WARN", "no airport site (HKIA missing?)"))
    else:
        out.append(("PASS", "airport site present (HKG)"))
    return out