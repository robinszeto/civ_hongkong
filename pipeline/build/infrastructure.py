"""Tile improvements (Hong Kong): rail, roads, the airport and the principal port sites (docs/HK_PLAN.md §5.5).

Roads and rail are emitted as true polylines (v2): the source lines from hk_osm (OpenStreetMap via Overpass,
clipped to the 18 districts, Douglas–Peucker at 0.2 km) are projected to map km and stored whole —
[cls/tier, name, [x0, y0, x1, y1, …]] — so the map draws them at source fidelity instead of quantising every
line onto the 0.5 km hex grid (interchanges, dual carriageways and curving harbour crossings survive). A
stretch is emitted as the extra "crossing" class/tier — drawn dashed — when it is a tunnel or a water span:
the Transport Department's underground centreline (ELEVATION < 0, joined per segment by proximity, or by
street name when the geometry does not match) says so, or ≥60% of the stretch's vertices fall on water hexes
(the Tuen Mun – Chek Lap Kok Tunnel, the HK–Zhuhai–Macao Bridge link road, the harbour rail tunnels).
Flyovers over land stay solid roads; a coastal road that only grazes a seaward hex centre stays solid.

Ferry routes (OSM route=ferry) are re-routed over the map's water hexes by build/searoute.py: the source
two-point lines often cut across headlands, so an A* pass clips them to the frame, snaps the ends to
connected water, skirts islands and returns a water-only polyline (or is dropped).

Road classes (index order = priority on a shared link pair): motorway, trunk, primary, secondary.
Rail tiers: 0 heavy rail (MTR heavy rail, East Rail, West Rail), 1 light rail (incl. the airport APM),
2 tram (Hong Kong Tramways).

Sites: one airport — Hong Kong International Airport (runway geometry from hk_osm; the Airport Authority's
official traffic statistics are not available as an open file, so passenger figures are null with a note,
never 0). Ports: the landuse=port areas OSM carries inside HK (Kwai Tsing's container terminals and public
cargo working areas); throughput figures are null with a note (no open official aggregate).
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from .locate import Locator
from .searoute import WaterRouter

REQUIRES = ["_world", "hk_osm", "hk_td_roads", "cities.json"]
PRODUCES = ["infrastructure.json"]

VERSION = 2  # v2: roads/rail as polylines ([cls, name, [x0, y0, …]]), not hex links
SITE_RINGS = 2

ROAD_CLASSES = [
    {"id": "motorway", "name": "高速公路"},
    {"id": "trunk", "name": "主幹路"},
    {"id": "primary", "name": "主要道路"},
    {"id": "secondary", "name": "次要道路"},
    {"id": "tertiary", "name": "Third-class road (incl. link)"},
    {"id": "crossing", "name": "隧道／橋樑（虛線示意）"},
]
# tertiary / tertiary_link join the ladder as the fifth class; with INCLUDE_MINOR_ROADS the query also
# carries unclassified / residential, which land in the same fifth class (a toggle, off by default: the
# residential web is several times the size of the tertiary one and the map is a schematic of the network).
INCLUDE_MINOR_ROADS = False
MINOR_QUERY_CLASSES = ("tertiary", "tertiary_link") + (("unclassified", "residential") if INCLUDE_MINOR_ROADS else ())
TERTIARY_CLASSES = set(MINOR_QUERY_CLASSES)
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
    "roads": "OpenStreetMap 的 highway=motorway／trunk／primary／secondary／tertiary／tertiary_link 線形（Overpass 提取，裁剪到 18 區邊界，"
             "0.2 km 簡化），以折線原形保留（v2，不再柵格化到六角），地圖按級別粗細繪製。"
             "隧道／橋樑以「隧道／橋樑」級虛線示意：識別依據為運輸處道路網（第二代）中線之 ELEVATION（負＝地下、"
             "正＝高架橋）按街名對應，或六成以上頂點落入水域者。僅作地圖示意。",
    "rail": "OpenStreetMap 的鐵路線形（0.2 km 簡化，折線原形保留），分三級：重型鐵路（railway=rail）、"
            "輕鐵（railway=light_rail，含機場自動旅客捷運系統 APM）、電車（railway=tram）；已排除 service／disused 線路。"
            "海底隧道與橋樑以「隧道／橋樑」級虛線示意。僅作地圖示意。",
    "airports": "香港僅有一座民用機場（赤鱲角），跑道線形取自 OpenStreetMap；客運吞吐量留空（見 notes）。",
    "ports": "OpenStreetMap 暫無香港的 landuse=port 用地面（way 與 relation 兩種查詢皆無結果；貨櫃碼頭沒有標成此類用地面），"
             "本版不顯示港口數置；吞吐量留空（見 notes）。",
    "ferries": "OpenStreetMap 的 route=ferry 航線（Overpass 提取，裁剪到香港範圍，0.1 km 簡化），以虛線航線繪製；"
               "只顯示 OSM 有測繪的航線，班次、票價與營運商不在此。主題公園的筏子（Rafts）已排除。",
    "border_control": "八個陸路邊境管制站（羅湖、落馬洲、落馬洲支線、文錦渡、沙頭角、深圳灣、香園圍、港珠澳大橋香港口岸）："
                      "自 OpenStreetMap 的 border_control=yes 及名稱含「管制站」的地物，按關係＞路徑＞節點的優先次序"
                      "取每個管制站的代表點（地物中心）。",
}
NOTES = {
    "airports": "機場管理局（AAHK）的客運統計沒有開放檔案下載，本版不顯示旅客吞吐量（null，非 0）；樞紐分級 L 為本項目按公開事實的編輯判斷（HKIA 每年客運量均超過一千萬人次）。詳見 AAHK 年報。",
    "ports": "貨櫃碼頭吞吐量由各碼頭經營公司自行公布，沒有官方的開放彙總檔案，本版不顯示吞吐量（null，非 0）；"
             "港口數置亦因 OpenStreetMap 沒有對應用地面而不顯示（null，非 0）。",
    "ferries": "航線位置為 OpenStreetMap 測繪的概括線形，僅作示意；沒有班次、票價或載客量數據，因此不顯示（null，非 0）。"
               "跨境航線只畫香港範圍內的一段。",
    "border_control": "管制站數置取 OSM 地物中心，落在該管制站所在的六邊形或最近的海旁格；深圳灣管制站港方口岸區位於深圳水域，"
                      "因此標在邊界附近的海格上。此層只表示位置，不含出入境人次（政府沒有分管制站的開放月度序列）。",
}


FOREIGN = -2


def _dp_simplify(pts: list[tuple], tol: float) -> list[tuple]:
    """Douglas–Peucker over map km (the source already simplified at 0.2 km; the fifth road class re-runs
    at a coarser tolerance so the local web stays inside the load budget)."""
    if len(pts) < 3:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        worst, idx = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / math.sqrt(l2) if l2 else math.hypot(px - ax, py - ay)
            if d > worst:
                worst, idx = d, i
        if worst > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(pts, keep) if k]


def _road_tolerance(f: dict) -> float | None:
    """Per-feature simplification tolerance: the fifth road class (tertiary and links) at 0.4 km."""
    return 0.4 if f.get("class") in TERTIARY_CLASSES else None


# A stretch is a crossing (tunnel / bridge) when it runs over the water between land: three consecutive
# vertices on water hexes, or — for a long open-water span — 60% of its vertices on water. A coastal road
# whose hex centres merely graze the seaward side keeps solid runs.
WATER_RUN_CROSSING = 3
WATER_FRAC_CROSSING = 0.6
WATER_MEDIAN_LANDNB = 1.5  # water hexes with at most ~1 land neighbour on average = open water, not a coast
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
            # Name the chain after its longest *named* way, skipping unnamed ones. Picking the longest way
            # outright lost the line name whenever a long unnamed stretch happened to be in the chain — which is
            # how the MTR's tunnel lines ended up partly nameless even when their OSM ways carry names.
            names = [(len(items[seed][0]), items[seed][1])]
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
                    names.append((len(items[nxt[0]][0]), items[nxt[0]][1]))
                    if end == 0:
                        pts += nxt[1]
                    else:
                        pts = nxt[1] + pts
            named = [n for n in names if n[1]]
            name = max(named)[1] if named else ""
            out.append((pts, name))
    return out


TD_JOIN_KM = 0.06  # an OSM vertex this close to a TD underground centreline is on that tunnel (a parallel
                   # street a block away stays solid)


def _near_elev(bucket: dict, x: float, y: float, tol: float, en: str, zh: str) -> bool:
    """True when a TD underground centreline vertex sits within `tol` of (x, y) AND belongs to the same
    street (English or Chinese key): the join must not dash a surface street that merely runs past a
    tunnel portal a block away."""
    gx, gy = int(x // 0.25), int(y // 0.25)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for vx, vy, vk_e, vk_z in bucket.get((gx + dx, gy + dy), ()):
                if abs(vx - x) <= tol and abs(vy - y) <= tol and ((en and vk_e == en) or (zh and vk_z == zh)):
                    return True
    return False


def polylines(grid: HexGrid, proj, owner: list[int], features, cls_of_feature, label_of_feature,
              crossing_cls: int | None = None, cross_of_feature=None, keep_names: bool = False,
              elev_bucket: dict | None = None, net_grid: HexGrid | None = None,
              net_owner: list[int] | None = None, tolerance_of_feature=None) -> list[list]:
    """Entries [cls/tier, name, [x0, y0, x1, y1, …]] in map km on the COORD_SCALE_KM grid: the source lines
    projected and joined into continuous chains per class, so the map draws roads and rail at source
    fidelity. A stretch is a `crossing_cls` crossing (drawn dashed) when it runs over water (a continuous
    water run of WATER_RUN_CROSSING vertices, or WATER_FRAC_CROSSING of its vertices on water hexes), or
    when the Transport Department says so: `cross_of_feature` (the street's centreline is mostly
    underground) or `elev_bucket` (vertices sitting on an underground TD centreline) — so a way that mixes
    tunnel, bridge and surface runs splits into the right pieces. Surface roads carry no name (nothing
    reads it); crossings always do, and `keep_names` (rail) keeps every line's name — the MTR line colours
    and station tooltips need it."""
    by_class: dict[int, list[tuple[list, str]]] = {}

    def water_span(pts):
        """(longest run of consecutive water vertices, share of water vertices, median land-neighbour count
        of the water hexes). A coastal road hugs the shore: its seaward hexes still touch land inland (2-4
        land neighbours). A bridge or tunnel over the harbour runs over open water: its hexes touch little
        or no land (0-1). The median separates the two where a share or a run alone cannot. Vertex verdicts
        come from the sub-hex network grid when one is given."""
        best = cur = wet = 0
        land_nbs = []
        for x, y in pts:
            c = (net_grid or grid).cell_at(x, y)
            is_wet = c >= 0 and (net_owner or owner)[c] < 0
            wet += is_wet
            cur = cur + 1 if is_wet else 0
            best = max(best, cur)
            if is_wet:
                ng = net_grid or grid
                land_nbs.append(sum(1 for j in ng.neighbours(c) if j >= 0 and (net_owner or owner)[j] >= 0))
        median = sorted(land_nbs)[len(land_nbs) // 2] if land_nbs else 99
        return best, (wet * 1.0 / len(pts) if pts else 0.0), median

    for f in features:
        cls = cls_of_feature(f)
        if cls is None:
            continue
        pts = [proj(lon, lat) for lon, lat in f["line"]]
        if tolerance_of_feature is not None:
            tol = tolerance_of_feature(f)
            if tol:
                pts = _dp_simplify(pts, tol)
        if len(pts) < 2:
            continue
        flags = None
        if crossing_cls is not None:
            if cross_of_feature and cross_of_feature(f):
                flags = [True] * len(pts)
            if elev_bucket:
                en, zh = _name_keys(f)
                if flags is None:
                    flags = [False] * len(pts)
                for i, (x, y) in enumerate(pts):
                    if _near_elev(elev_bucket, x, y, TD_JOIN_KM, en, zh):
                        flags[i] = True
        # split into runs of one crossing flag; each run crosses on its own flag or water share
        runs: list[tuple[list, bool]] = []
        for p, fl in zip(pts, flags or [False] * len(pts)):
            if runs and runs[-1][1] == fl:
                runs[-1][0].append(p)
            else:
                runs.append(([p], fl))
        for run, fl in runs:
            if len(run) < 2:
                continue
            span, frac, median = water_span(run)
            open_water = median <= WATER_MEDIAN_LANDNB  # water hexes away from any shore: a span, not a coast
            is_cross = fl or (open_water and (span >= WATER_RUN_CROSSING or frac >= WATER_FRAC_CROSSING))
            named = keep_names or is_cross
            by_class.setdefault(crossing_cls if is_cross else cls, []).append(
                (run, (label_of_feature(f) or "") if named else ""))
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
    centreline segments for that street are underground (ELEVATION < 0), so the OSM way sharing the name is
    a tunnel and not a surface street with one raised section (the per-segment join in polylines() then
    only dashes the tunnel stretches; a name-majority flyover alone does not qualify). Joined on the
    English name first, the Chinese name as fallback."""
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
        if not rec or not rec.get("n") or rec.get("lo", 0) >= 0:
            return False
        return rec.get("nneg", 0) * 2 >= rec["n"]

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
    # Sub-hex network grid (world.py): the land / water verdicts for polyline vertices. Older _world files
    # without it fall back to the terrain grid.
    net_grid = HexGrid(**world["net_grid"]) if world.get("net_grid") else grid
    net_owner = world.get("net_owner") or owner
    loc = Locator(world)
    ferry_router = WaterRouter(grid, owner, world["water"], quantum=COORD_SCALE_KM)

    # TD underground centreline vertices (tunnels), bucketed for the per-segment join. Flyovers over land
    # stay solid roads: the dashed crossing class is for tunnels and water spans, not for every viaduct.
    elev_bucket: dict[tuple[int, int], list] = defaultdict(list)
    for seg in td.get("elevated") or []:
        if (seg.get("elev") or 0) >= 0:
            continue
        ek, zk = _norm_en(seg.get("ename")), _norm_zh(seg.get("cname"))
        for lon, lat in seg.get("line") or []:
            x, y = proj(lon, lat)
            elev_bucket[(int(x // 0.25), int(y // 0.25))].append((x, y, ek, zk))

    class_idx = {c["id"]: i for i, c in enumerate(ROAD_CLASSES)}
    roads = polylines(grid, proj, owner, osm.get("roads") or [],
                      lambda f: class_idx.get(f.get("class")), road_label,
                      crossing_cls=ROAD_CROSSING, cross_of_feature=road_crossing_fn(td),
                      elev_bucket=elev_bucket, net_grid=net_grid, net_owner=net_owner,
                      tolerance_of_feature=_road_tolerance)
    rail_feats = [dict(f, _tier=f.get("tier", 0)) for f in osm.get("rail") or []]
    rail = polylines(grid, proj, owner, rail_feats,
                     lambda f: f.get("_tier", 0), lambda f: _clean(f.get("name")),
                     crossing_cls=RAIL_CROSSING, keep_names=True, net_grid=net_grid, net_owner=net_owner)

    # quality guard: the emitted network must cover roughly the source kilometres (a dropped or doubled
    # family of lines shows up here; the connectivity guard lives in pipeline/check.py)
    def km_of(entries):
        tot = 0.0
        for e in entries:
            line = e[2]
            for i in range(0, len(line) - 2, 2):
                tot += math.hypot((line[i + 2] - line[i]) * COORD_SCALE_KM, (line[i + 3] - line[i + 1]) * COORD_SCALE_KM)
        return tot

    stats = osm.get("stats") or {}
    src = {"roads": sum(v.get("km", 0) for k, v in stats.items() if k in ("motorway", "trunk", "primary", "secondary", "tertiary", "tertiary_link")),
           "rail": sum(v.get("km", 0) for k, v in stats.items() if k in ("heavy_rail", "light_rail", "tram"))}
    got = {"roads": km_of(roads), "rail": km_of(rail)}
    print(f"    network {got['roads']:.0f} km road / {got['rail']:.0f} km rail (source {src['roads']:.0f} / {src['rail']:.0f})")
    for tag in ("roads", "rail"):
        if src[tag] > 0 and abs(got[tag] - src[tag]) / src[tag] > 0.15:
            print(f"    WARN: {tag} polyline km {got[tag]:.0f} vs source {src[tag]:.0f} (>15% apart)")

    # --- rail stations: OSM railway=station|halt dots, placed on the nearest heavy / light rail line -------
    stations = []
    k = COORD_SCALE_KM
    buckets: dict[tuple[int, int], list] = defaultdict(list)
    for cls, name, line in rail:
        if cls not in (0, 1):  # heavy rail and light rail; trams have no station dots
            continue
        for i in range(0, len(line), 2):
            x, y = line[i] * k, line[i + 1] * k
            buckets[(int(x // 0.5), int(y // 0.5))].append((x, y, cls, name))
    for s in osm.get("stations") or []:
        x, y = proj(s["lon"], s["lat"])
        best, bd = None, 0.45
        for gx in (-1, 0, 1):
            for gy in (-1, 0, 1):
                for vx, vy, cls, name in buckets.get((int(x // 0.5) + gx, int(y // 0.5) + gy), ()):
                    d = math.hypot(vx - x, vy - y)
                    if d <= bd:
                        best, bd = (cls, name), d
        if best is None:
            # roster / supplement stations with no line geometry nearby (mirror snapshots lost the island
            # lines) still get their dot at the true point; other line-less OSM nodes are noise and stay out
            if not (s.get("supplement") or s.get("roster")):
                continue
            best = (0, None)
        stations.append({"name": s.get("name"), "name_en": s.get("name_en"),
                         "x": round(x, 2), "y": round(y, 2), "line": best[1], "tier": best[0]})
    stations.sort(key=lambda s: (s["tier"], str(s.get("name_en") or s.get("name") or "")))
    print(f"    {len(stations)} rail stations placed on the lines")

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

    # --- ferry routes: re-route the OSM way over water so the dashed line never crosses land ------------
    ferries = []
    skipped_ferries = []
    for f in sorted(osm.get("ferries") or [], key=lambda f: str(f.get("name") or f.get("name_en") or "")):
        name = _clean(f.get("name")) or _clean(f.get("name_en"))
        pts = [proj(lon, lat) for lon, lat in f.get("line") or []]
        routed = ferry_router.route(pts) if name and len(pts) >= 2 else None
        if not routed:
            if name:
                skipped_ferries.append(name)
            continue
        line = []
        for x, y in routed:
            line += [int(round(x / COORD_SCALE_KM)), int(round(y / COORD_SCALE_KM))]
        if len(line) >= 4:
            ferries.append([name, line])
    ferries.sort(key=lambda f: f[0])

    # --- border control points: one representative point per cross-boundary control point ---------------
    border_control = []
    for b in sorted(osm.get("border_control") or [], key=lambda b: b.get("id") or ""):
        try:
            x, y = proj(float(b["lon"]), float(b["lat"]))
        except (KeyError, TypeError, ValueError):
            continue
        cell = grid.cell_at(x, y)  # any cell: the Shenzhen Bay HK port area sits on water outside the 18 districts
        if cell < 0:
            continue
        xs, ys = loc.settle(x, y, cell)
        border_control.append({
            "id": b.get("id"), "name": b.get("name"), "name_en": b.get("name_en"),
            "x": xs, "y": ys, "cell": cell,
            "county": None, "cbsa": loc.city_of(cell), "state": loc.state_of(cell),
            "osm_type": b.get("osm_type"), "osm_id": b.get("osm_id"),
        })

    # vintage lives in the interim wrapper, not in the payload load_interim() returns
    osm_vintage = load_interim_payload("hk_osm").get("vintage")
    vintage = {"roads": osm_vintage, "rail": osm_vintage,
               "ports": "OpenStreetMap landuse=port（Overpass 提取）",
               "airports": "OpenStreetMap 跑道線形；機場數置",
               "ferries": osm_vintage,
               "border_control": osm_vintage,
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
        "stations": stations,  # [name, name_en, x, y, line, tier] — map km, on the nearest heavy / light rail line
        "ports": ports,
        "airports": [airport] if airport else [],
        "ferries": ferries,  # [[name, [x0, y0, x1, y1, …]], …] — map km on the coord_scale grid
        "border_control": border_control,  # one point per cross-boundary control point
    })
    print(f"    roads {len(roads)} polylines, rail {len(rail)} polylines, {len(ports)} ports, "
          f"ferries {len(ferries)}, border posts {len(border_control)}, "
          f"airport {'HKG' if airport else 'missing'}")
    if skipped_ferries:
        print(f"    ! {len(skipped_ferries)} ferry route(s) had no connected water path and were skipped: "
              + "、".join(skipped_ferries[:6]) + ("…" if len(skipped_ferries) > 6 else ""))


def check(web_dir: Path) -> list[tuple[str, str]]:
    import json

    out: list[tuple[str, str]] = []
    p = Path(web_dir) / "infrastructure.json"
    if not p.exists():
        return [("NOTE", "infrastructure.json missing (run: uv run python -m pipeline build infrastructure)")]
    infra = json.loads(p.read_text(encoding="utf-8"))
    if not infra.get("rail"):
        out.append(("FAIL", "infrastructure.json has no rail links (MTR missing?)"))
    else:
        out.append(("PASS", f"rail: {len(infra['rail'])} links in {len(infra['rail_tiers'])} tiers"))
    # Every MTR station on the roster must sit on heavy-rail geometry. The Overpass query once fetched only
    # railway=rail and missed the underground railway=subway ways, leaving the Island Line (and every other
    # underground line) as station dots with no track under them; this makes that failure loud.
    stations = infra.get("stations") or []
    heavy = [entry for entry in infra.get("rail") or [] if entry[0] == 0]
    if heavy and stations:
        try:
            from ..sources.hk_osm import MTR_ROSTER
        except Exception:  # pragma: no cover - the roster is a plain constant
            MTR_ROSTER = []
        if MTR_ROSTER:
            scale = infra.get("coord_scale") or 1
            polys = [[(flat[i] * scale, flat[i + 1] * scale) for i in range(0, len(flat), 2)]
                     for _, _, flat in heavy]
            by_name = {(s.get("name_en") or "").strip().casefold(): s for s in stations}
            off = []
            for name in MTR_ROSTER:
                s = by_name.get(name.casefold())
                if s is None:
                    off.append(name)
                    continue
                best = math.inf
                for pts in polys:
                    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                        dx, dy = bx - ax, by - ay
                        L = dx * dx + dy * dy
                        t = 0.0 if L == 0 else max(0.0, min(1.0, ((s["x"] - ax) * dx + (s["y"] - ay) * dy) / L))
                        best = min(best, math.hypot(s["x"] - (ax + t * dx), s["y"] - (ay + t * dy)))
                        if best <= 0.5:
                            break
                    if best <= 0.5:
                        break
                if best > 0.5:
                    off.append(name)
            if off:
                out.append(("FAIL", f"rail: {len(off)}/{len(MTR_ROSTER)} MTR stations are not on a rail line "
                                    f"({', '.join(off[:6])}{'…' if len(off) > 6 else ''})"))
            else:
                out.append(("PASS", f"rail: all {len(MTR_ROSTER)} MTR stations sit on a rail line"))
    if not infra.get("roads"):
        out.append(("WARN", "infrastructure.json has no road links"))
    else:
        out.append(("PASS", f"roads: {len(infra['roads'])} links"))
    if not infra.get("airports"):
        out.append(("WARN", "no airport site (HKIA missing?)"))
    else:
        out.append(("PASS", "airport site present (HKG)"))
    ferries = infra.get("ferries") or []
    if not ferries:
        out.append(("WARN", "no ferry routes (hk_osm ferries chunk missing?)"))
    else:
        out.append(("PASS", f"ferries: {len(ferries)} route segments"))
        wp = Path(web_dir) / "world.json"
        if wp.exists():
            try:
                world = json.loads(wp.read_text(encoding="utf-8"))
                g = HexGrid(**world["grid"])
                water = world["water"]
                scale = infra.get("coord_scale") or 1
                land = samples = 0
                for _, line in ferries:
                    pts = [(line[i] * scale, line[i + 1] * scale) for i in range(0, len(line), 2)]
                    for a, b in zip(pts, pts[1:]):
                        n = max(1, math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / 0.1))
                        for k in range(n + 1):
                            t = k / n
                            c = g.cell_at(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                            samples += 1
                            if c >= 0 and water[c] == 0:
                                land += 1
                if land:
                    out.append(("FAIL", f"ferries: {land}/{samples} sampled points on land (water-only routing failed)"))
                else:
                    out.append(("PASS", f"ferries: water-only, {samples} sampled points"))
            except (ValueError, OSError, KeyError) as exc:
                out.append(("WARN", f"ferries: could not verify water-only routing: {exc}"))
    border = infra.get("border_control") or []
    if len(border) < 8:
        out.append(("WARN", f"border control points: {len(border)}/8 found (OSM snapshot or cache incomplete)"))
    else:
        out.append(("PASS", f"border control points: all {len(border)} control points placed"))
    return out
