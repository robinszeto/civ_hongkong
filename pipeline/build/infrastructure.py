"""Tile improvements (Hong Kong): rail, roads, the airport and the principal port sites (docs/HK_PLAN.md §5.5).

Roads and rail are emitted as true polylines (v2): the source lines from hk_osm (OpenStreetMap via Overpass,
clipped to the 18 districts, Douglas–Peucker at 0.2 km) are projected to map km and stored whole —
[cls/tier, name, [x0, y0, x1, y1, …]] — so the map draws them at source fidelity instead of quantising every
line onto the 0.5 km hex grid (interchanges, dual carriageways and curving harbour crossings survive). A line
is emitted as the extra "crossing" class/tier when it is a tunnel / bridge / causeway: the Transport
Department's ELEVATION tag says so (road_crossing_fn), or at least 40% of its vertices fall on water hexes
(the Tuen Mun – Chek Lap Kok Tunnel, the HK–Zhuhai–Macao Bridge link road, the harbour rail tunnels).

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

import re
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from .locate import Locator

REQUIRES = ["_world", "hk_osm", "hk_td_roads", "cities.json"]
PRODUCES = ["infrastructure.json"]

VERSION = 2  # v2: roads/rail as polylines ([cls, name, [x0, y0, …]]), not hex links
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
             "0.2 km 簡化），以折線原形保留（v2，不再柵格化到六角），地圖按級別粗細繪製。"
             "隧道／橋樑以「隧道／橋樑」級虛線示意：識別依據為運輸處道路網（第二代）中線之 ELEVATION（負＝地下、"
             "正＝高架橋）按街名對應，或四成以上頂點落入水域者。僅作地圖示意。",
    "rail": "OpenStreetMap 的鐵路線形（0.2 km 簡化，折線原形保留），分三級：重型鐵路（railway=rail）、"
            "輕鐵（railway=light_rail，含機場自動旅客捷運系統 APM）、電車（railway=tram）；已排除 service／disused 線路。"
            "海底隧道與橋樑以「隧道／橋樑」級虛線示意。僅作地圖示意。",
    "airports": "香港僅有一座民用機場（赤鱲角），跑道線形取自 OpenStreetMap；客運吞吐量留空（見 notes）。",
    "ports": "OpenStreetMap 暫無香港的 landuse=port 用地面（way 與 relation 兩種查詢皆無結果；貨櫃碼頭沒有標成此類用地面），"
             "本版不顯示港口數置；吞吐量留空（見 notes）。",
}
NOTES = {
    "airports": "機場管理局（AAHK）的客運統計沒有開放檔案下載，本版不顯示旅客吞吐量（null，非 0）；樞紐分級 L 為本項目按公開事實的編輯判斷（HKIA 每年客運量均超過一千萬人次）。詳見 AAHK 年報。",
    "ports": "貨櫃碼頭吞吐量由各碼頭經營公司自行公布，沒有官方的開放彙總檔案，本版不顯示吞吐量（null，非 0）；"
             "港口數置亦因 OpenStreetMap 沒有對應用地面而不顯示（null，非 0）。",
}


FOREIGN = -2
WATER_FRAC_CROSSING = 0.4  # a line with at least this share of vertices on water is a crossing (tunnel / bridge)
JOIN_TOL_KM = 0.03  # ways whose endpoints sit within this distance join into one polyline
# v2 polyline coordinates are integers in units of COORD_SCALE_KM (50 m): the same precision as 2-decimal km
# but shorter tokens, which is what keeps the whole network inside the ~300 kB load budget. The frontend
# multiplies by `coord_scale` from the file.
COORD_SCALE_KM = 0.05


def _merge_chains(items: list[tuple[list, str]], tol: float = JOIN_TOL_KM) -> list[tuple[list, str]]:
    """Join OSM ways into continuous polylines: ways sharing an endpoint (within `tol`) become one chain, so
    the file holds one entry per continuous road / rail run instead of one per source way (the per-way
    overhead is what made a 0.2 km network megabytes). The chain keeps the longest way's name."""
    parent = list(range(len(items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    buckets: dict[tuple[int, int], list[int]] = {}
    for i, (pts, _) in enumerate(items):
        for pt in (pts[0], pts[-1]):
            key = (round(pt[0] / tol), round(pt[1] / tol))
            for j in buckets.get(key, ()):
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri
            buckets.setdefault(key, []).append(i)
    groups: dict[int, list[int]] = {}
    for i in range(len(items)):
        groups.setdefault(find(i), []).append(i)

    def near(p, q) -> bool:
        return abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol

    out = []
    for members in groups.values():
        members.sort(key=lambda i: -len(items[i][0]))
        used: set[int] = set()
        for seed in members:
            if seed in used:
                continue
            used.add(seed)
            pts = list(items[seed][0])
            name = items[seed][1]
            for end in (0, 1):  # grow the tail, then the head
                for _ in range(len(members)):
                    tip = pts[-1] if end == 0 else pts[0]
                    nxt = None
                    for j in buckets.get((round(tip[0] / tol), round(tip[1] / tol)), ()):
                        if j in used or j == seed:
                            continue
                        jp = items[j][0]
                        if near(jp[0], tip):
                            nxt = (j, jp[1:])
                            break
                        if near(jp[-1], tip):
                            nxt = (j, list(reversed(jp))[1:])
                            break
                    if nxt is None:
                        break
                    used.add(nxt[0])
                    if end == 0:
                        pts += nxt[1]
                    else:
                        pts = nxt[1] + pts
            out.append((pts, name))
    return out


def polylines(grid: HexGrid, proj, owner: list[int], features, cls_of_feature, label_of_feature,
              crossing_cls: int | None = None, cross_of_feature=None) -> list[list]:
    """Entries [cls/tier, name, [x0, y0, x1, y1, …]] in map km, rounded to 10 m: the source lines projected,
    joined into continuous chains per class, so the map draws roads and rail at source fidelity.
    `cross_of_feature` (the Transport Department's ELEVATION tag) or a water-heavy vertex share turns a line
    into the `crossing_cls` class/tier — tunnels, bridges and causeways the map draws dashed."""
    by_class: dict[int, list[tuple[list, str]]] = {}
    for f in features:
        cls = cls_of_feature(f)
        if cls is None:
            continue
        pts = [proj(lon, lat) for lon, lat in f["line"]]
        if len(pts) < 2:
            continue
        is_cross = False
        if crossing_cls is not None:
            is_cross = bool(cross_of_feature(f)) if cross_of_feature else False
            if not is_cross:
                wet = 0
                for x, y in pts:
                    c = grid.cell_at(x, y)
                    if c >= 0 and owner[c] < 0:
                        wet += 1
                is_cross = wet * 1.0 / len(pts) >= WATER_FRAC_CROSSING
        # surface roads carry no name (nothing reads it yet); crossings and rail keep theirs (tooltips,
        # MTR line colours) — the name strings are a sizeable share of the load budget
        by_class.setdefault(crossing_cls if is_cross else cls, []).append(
            (pts, (label_of_feature(f) or "") if crossing_cls is not None and is_cross else ""))
    out = []
    for cls in sorted(by_class):
        for pts, name in _merge_chains(by_class[cls]):
            out.append([cls, name or None, [round(v / COORD_SCALE_KM) for p in pts for v in p]])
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
    roads = polylines(grid, proj, owner, osm.get("roads") or [],
                      lambda f: class_idx.get(f.get("class")), road_label,
                      crossing_cls=ROAD_CROSSING, cross_of_feature=road_crossing_fn(td))
    rail_feats = [dict(f, _tier=f.get("tier", 0)) for f in osm.get("rail") or []]
    rail = polylines(grid, proj, owner, rail_feats,
                     lambda f: f.get("_tier", 0), lambda f: _clean(f.get("name")),
                     crossing_cls=RAIL_CROSSING)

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
        "coord_scale": COORD_SCALE_KM,  # v2 polyline coords are integers in these units (map km)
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
    print(f"    roads {len(roads)} polylines, rail {len(rail)} polylines, {len(ports)} ports, "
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