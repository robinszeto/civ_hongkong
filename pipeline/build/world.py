"""The map itself: hex grid, land/water, relief, land cover, districts, rivers and reservoirs.

Hong Kong edition (docs/HK_PLAN.md §2, §5.1). The frame and projection are fixed in core/geo.py (equirectangular
centred on 114.158°E / 22.35°N; 92 × 69 map km, 0.375 km hexes → ~144 × 124 cells). The territory and the 18
District Council districts come only from hk_boundaries (Home Affairs Department); neighbouring mainland coasts
come from Natural Earth (foreign land, fogged). The Lands Department 5 m DTM gives land elevation (SRTM 30 m
fills in the neighbouring mainland it does not cover), the GEBCO 15 arc-second grid the sea depth, MODIS
MCD12Q1 (via NASA GIBS) the land cover, and hk_osm (OpenStreetMap) the rivers, reservoirs and park boundaries.

There is no county tier, no South China Sea inset, no dashed line and no island-label machinery here: Hong Kong
is one territory of 18 districts, and the only "national" boundary on the map is the land border with the
mainland (where a district hex meets a foreign hex).

Also saves interim "_world" (grid + projection + per-cell owner/water/cover + pct) so the other builders (and
build/locate.py) can drop their data onto the same hexes.
"""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

from ..core import hk
from ..core.geo import MAP_HEIGHT_KM, MAP_WIDTH_KM, Shape, ShapeIndex, hillshade, hk_projection
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import load_interim, save_interim, write_web

REQUIRES = ["hk_boundaries", "natural_earth", "hk_dtm", "srtm", "gebco", "hk_landcover", "hk_osm"]
PRODUCES = ["_world", "world.json"]

VERSION = 1
HEX_RADIUS_KM = 0.5  # ~108 × 93 cells over the 92 × 69 km frame. A 0.375 km terrain grid was tried and
# reverted: at that scale a hex's seven voting points fit inside one 500 m MODIS pixel, so a single
# misread (or a maritime district polygon) decides the whole hex — it dammed the eastern harbour
# channel and swallowed the Wan Chai–Central waterfront, pushing its roads and rail out to sea. The
# sub-hex resolution lives where it is safe and useful: NETWORK_HEX_RADIUS_KM, the network layer's
# vertex verdicts.

# Cell owner codes (besides district index >= 0)
WATER, FOREIGN = -1, -2

NOTICE = {
    "text": "本地圖僅供個人學習、研究使用。",
    "boundary": "行政邊界（全港輪廓與 18 個區議會分區）依據民政事務總署開放數據「區界」檔案繪制；"
    "鄰地（內地海岸）輪廓取自 Natural Earth；鐵路、道路、河流、水塘與郊野公園邊界線形取自 OpenStreetMap"
    "（© OpenStreetMap contributors，ODbL 1.0），僅作地圖示意。",
    "sources": ["hk_boundaries", "natural_earth", "hk_osm"],
}

# --- tables (written to world.json so the frontend and Almanac read one definition) -------------------------

LAND, OCEAN, COAST, LAKE = range(4)
TIDAL_SEA_SHARE = 0.5  # share of GEBCO samples below 0 m that keeps a sea-centred hex as water
# The water class is the *shelf*, not a depth: shore = the ring of sea hexes that touch land, open sea = the rest.
# It used to be "deeper than 200 m" (chinaciv's China-scale shelf edge, never reached in Hong Kong's 0–69 m
# waters); a 20 m isobath would put a shelf-glow line along every hex edge at that contour, which the water art
# draws as a honeycomb across the harbour. Depth is carried by the bands below instead.
# Sea depth bands (metres below datum) → tile colour, cut for a harbour rather than a continent. The colour is
# interpolated along the depth, so the sea reads as a continuous ramp through the four band colours.
DEPTH_EDGES = (10, 20, 50)
DEPTH_TABLE = [
    {"id": 0, "name": "淺海 0–10 米", "color": "#4a8fb8", "rule": "GEBCO 水深 0–10 米：近岸淺灘、避風塘與潮間水域。"},
    {"id": 1, "name": "海 10–20 米", "color": "#35719b", "rule": "GEBCO 水深 10–20 米：維多利亞港航道、吐露港等主要水域。"},
    {"id": 2, "name": "深水 20–50 米", "color": "#245377", "rule": "GEBCO 水深 20–50 米：離岸較深水域。"},
    {"id": 3, "name": "深海 50 米以上", "color": "#16344f", "rule": "GEBCO 水深超過 50 米：本圖南部與東南外海。"},
]
WATER_TABLE = [
    {"id": LAND, "name": "陸地", "rule": "六邊形的 7 個採樣點（中心 + 6 個）中至少 4 個落在區議會分區邊界（民政事務總署）或"
     "鄰地（Natural Earth）輪廓內；水塘／湖泊輪廓（OpenStreetMap）優先於分區邊界（集水庫為水域）。"},
    {"id": OCEAN, "name": "遠海", "color": "#1b4266", "rule": "不與任何陸地六邊形相鄰的海域（離岸一格的其餘海面）。"},
    {"id": COAST, "name": "近海", "color": "#2d6d97", "rule": "與陸地六邊形相鄰的一圈海面（大陸棚）。水深由「水深分帶」表示。"},
    {"id": LAKE, "name": "水塘／湖泊", "color": "#3a80b0", "rule": "多數採樣點落在 OpenStreetMap 的水塘／湖泊輪廓（船灣淡水湖、"
     "萬宜水庫、城門水塘等）內的水域六邊形。"},
]

WATER_NOTE = (
    "區議會分區輪廓（民政事務總署）與 Natural Earth 鄰地輪廓在邊境一處銜接；重疊處以分區邊界為準（先判分區）。"
    "水塘／湖泊輪廓（hk_osm，OpenStreetMap）先於分區邊界判定，因此水塘格為水域（水塘／湖泊類），不屬於任何分區。"
    "GEBCO 平均高程高於海平面（且不到一半採樣點低於海平面）的海洋六邊形，若位於邊境帶（同時與本港和鄰地陸地相鄰），"
    "或所屬水體是陸包圍的孤立小水體（四格以下，MODIS 將陸地誤判為水），則改為陸地，歸屬相鄰陸地中的多數；"
    "與外海相通的水體（維多利亞港及其航道）一律保留為水域。"
    "海洋六邊形的高程為其低於海平面的 GEBCO 採樣點平均值（即水深）；底色再按水深分四帶"
    "（0–10、10–20、20–50、50 米以上，見「水深分帶」）。"
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # elevation samples below this inside a land hex are treated as sea floor
# Thresholds calibrated for Hong Kong's relief (highest point Tai Mo Shan 957 m; much of the territory is
# 0–400 m hills): chinaciv's China thresholds (85/260/2300/2700 m) assumed a continent.
RELIEF_FLAT_STD = 50
RELIEF_HILLS_STD = 170
RELIEF_MOUNTAIN_MEAN = 500
RELIEF_PEAK_MEAN = 750
RELIEF_TABLE = [
    {"id": FLAT, "name": "平原", "rule": f"六邊形內高程標準差小於 {RELIEF_FLAT_STD} 米。"},
    {"id": HILLS, "name": "丘陵", "rule": f"高程標準差 ≥ {RELIEF_FLAT_STD} 米。"},
    {"id": MOUNTAINS, "name": "山地", "rule": f"高程標準差 ≥ {RELIEF_HILLS_STD} 米，或平均高程 ≥ {RELIEF_MOUNTAIN_MEAN} 米。"},
    {"id": PEAKS, "name": "高山", "rule": f"平均高程 ≥ {RELIEF_PEAK_MEAN} 米（大帽山、大嶼山等山脊）。"},
]
RELIEF_NOTE = (
    "取自地政總署 5 米數碼地形模型（DTM，每 20 格取 1，約 100 米網格，每個六邊形約 65 個採樣點），"
    "只用高程 > 0 的陸地格，海面和水塘（以 0 表示）不計；若六邊形沒有 DTM 採樣點則改用 GEBCO。"
    f"若六邊形較低的 60% 採樣點是平坦低地（相差不到 40 米且低於 200 米），起伏降低一級（谷底／urban 平原）。"
    "明暗（山體暈渲）由每個六邊形以 DTM 採樣擬合的坡面梯度（m/km）與西北 45° 光源計算，"
    "0 為平地，正值向光、負值背光。水域六邊形一律為平原。"
)

URBAN_MIN_PCT = 20
# id, key, name, colour, hk_landcover groups, rule. Ids and keys are fixed by docs/DATA_CONTRACTS.md.
COVER = [
    (1, "forest_deciduous", "落葉林", "#4f7a35", ["forest_deciduous"], "森林（三類合計）為最大類，且落葉林（落葉針葉林、落葉闊葉林）為最大的森林類型。"),
    (2, "forest_evergreen", "常綠林", "#2f5a3a", ["forest_evergreen"], "森林為最大類，且常綠林（常綠針葉林、常綠闊葉林）為最大的森林類型。"),
    (3, "forest_mixed", "混交林", "#43703f", ["forest_mixed"], "森林為最大類，且混交林（含多樹草原，樹木覆蓋 30–60%）為最大的森林類型。"),
    (4, "scrub", "灌叢與荒草", "#c9b07a", ["scrub"], "灌叢（郁閉灌叢、稀疏灌叢）為最大類。"),
    (5, "grassland", "草原", "#a9b35a", ["grassland"], "草地與稀樹草原為最大類。"),
    (6, "pasture", "農林鑲嵌", "#8fb04e", ["pasture"], "耕地與自然植被鑲嵌（小塊農田夾雜林草）為最大類。"),
    (7, "cropland", "耕地", "#c2b84e", ["cropland"], "耕地為最大類。"),
    (8, "wetland", "濕地", "#4f8a6e", ["wetland"], "永久濕地為最大類。"),
    (9, "urban", "城鎮", "#8a8378", ["developed"], f"城市建設用地佔六邊形陸地採樣點的 ≥ {URBAN_MIN_PCT}%（無論其餘為何）。"),
    (10, "barren", "裸地", "#bfae95", ["barren"], "裸地（岩石、沙灘、裸土）為最大類。"),
    (11, "ice", "冰雪", "#e8eef2", ["ice"], "永久冰雪為最大類。"),
]
COVER_NOTE = (
    "取自 MODIS MCD12Q1 v061 IGBP 土地覆蓋 2024 年（經 NASA GIBS 以 0.005° 約 500 米像元提供），在每個陸地六邊形內按 "
    "0.25 千米格點採樣（約 10 個點）。水體與無數據像元不計；份額按其餘陸地點計算並取整到百分比，城鎮閾值按取整後的"
    "城市建設用地份額判斷。鄰地陸地也有覆蓋類型（霧化顯示），但份額（pct）只給本港陸地六邊形。"
)
# Groups competing for the dominant cover (urban is decided by its threshold first). Dict order breaks ties.
GROUPS = {
    "forest": ("forest_deciduous", "forest_evergreen", "forest_mixed"), "scrub": ("scrub",), "grassland": ("grassland",),
    "pasture": ("pasture",), "cropland": ("cropland",), "wetland": ("wetland",), "barren": ("barren",), "ice": ("ice",),
}
FOREST_ID = {"forest_deciduous": 1, "forest_evergreen": 2, "forest_mixed": 3}
GROUP_ID = {"scrub": 4, "grassland": 5, "pasture": 6, "cropland": 7, "wetland": 8, "barren": 10, "ice": 11}
URBAN_ID = 9
PCT = {
    "forest": ("forest_deciduous", "forest_evergreen", "forest_mixed"), "crop": ("cropland",), "pasture": ("pasture",),
    "grass": ("grassland",), "shrub": ("scrub",), "wetland": ("wetland",), "developed": ("developed",),
}
NOT_LAND = ("water", "nodata")
COVER_STEP_KM = 0.25

BOUNDARY_NOTE = (
    "本圖的「國界」即本港與內地的陸路邊境（深圳河、深圳灣及各邊境管制站一帶）：分區陸地六邊形與境外陸地六邊形"
    "相鄰的邊即邊境線（六邊形網格上的近似）。海上邊界不在本圖繪制。"
)


def classify_relief(mean: float, std: float) -> int:
    if mean >= RELIEF_PEAK_MEAN:
        return PEAKS
    if std >= RELIEF_HILLS_STD or mean >= RELIEF_MOUNTAIN_MEAN:
        return MOUNTAINS
    if std >= RELIEF_FLAT_STD:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 40 m, under 200 m): the hex is mostly
    valley floor / regraded urban land even if a range at its edge makes the whole hex look hilly."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 200 and lo[-1] - lo[0] < 40


def depth_band(metres: int) -> int:
    """Sea depth (negative elevation, metres) → DEPTH_TABLE id."""
    d = -metres
    for band, edge in enumerate(DEPTH_EDGES):
        if d < edge:
            return band
    return len(DEPTH_EDGES)


def dominant_cover(counts: Counter, land: int) -> int:
    """Cover id for a hex from its land-cover group counts (land = points that are not water or no-data)."""
    if not land:
        return 0
    if round(100 * counts["developed"] / land) >= URBAN_MIN_PCT:  # same rounding as pct.developed
        return URBAN_ID
    best, best_n = None, 0
    for g, members in GROUPS.items():
        n = sum(counts[m] for m in members)
        if n > best_n:
            best, best_n = g, n
    if best is None:
        return 0  # only developed land below the urban threshold
    if best == "forest":
        return FOREST_ID[max(GROUPS["forest"], key=lambda m: counts[m])]
    return GROUP_ID[best]


def simplify(points: list, min_km: float) -> list:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h):
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def join_lines(lines: list, tol: float = 0.3) -> list:
    """Greedily join polylines whose ends are within `tol` km (same as chinaciv's, tighter for HK scale)."""
    out = [list(l) for l in lines if len(l) >= 2]
    merged = True
    while merged and len(out) > 1:
        merged = False
        for a in range(len(out)):
            for b in range(a + 1, len(out)):
                la, lb = out[a], out[b]
                if math.dist(la[-1], lb[0]) <= tol:
                    out[a] = la + lb[1:]
                    out.pop(b)
                    merged = True
                    break
                if math.dist(la[-1], lb[-1]) <= tol:
                    out[a] = la + lb[::-1][1:]
                    out.pop(b)
                    merged = True
                    break
                if math.dist(la[0], lb[0]) <= tol:
                    out[a] = lb[::-1][:-1] + la
                    out.pop(b)
                    merged = True
                    break
                if math.dist(la[0], lb[-1]) <= tol:
                    out[a] = lb[:-1] + la
                    out.pop(b)
                    merged = True
                    break
            if merged:
                break
    return out


def hex_lattice(radius: float, step: float) -> list:
    """Offsets of a square lattice (spacing `step`) that fall inside a pointy-top hex."""
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


def _mean_std(st):
    n, s1, s2 = st
    if not n:
        return None, None
    m = s1 / n
    return m, math.sqrt(max(0.0, s2 / n - m * m))


# The network layer (roads / rail polylines) classifies its vertices' land / water verdicts on its own grid,
# 25% finer than the terrain grid: at terrain scale a hex centre near a shore smooths the coastline enough to put
# bridge abutments and harbour-edge vertices on the wrong side; 0.375 km keeps them honest. The terrain map
# itself stays on the terrain grid.
NETWORK_HEX_RADIUS_KM = HEX_RADIUS_KM * 0.75


def rasterise_ownership(grid, radius, proj, land_dems, sea_dem, dist_idx, foreign_idx, lake_idx, modis_water):
    """Per-cell ownership + water class: majority of 7 sample points (centre plus six at 60% of the radius),
    lake > MODIS water > district (tested before any Natural Earth country) > foreign > sea; then the sliver
    fix (border gaps and small isolated MODIS-misread pockets become land; water bodies that open into the
    sea never do). Returns (owner, water, stats_all, below_sea). Run for the terrain grid and for the finer
    network grid. `land_dems` is a sequence of land DEMs, in precedence order."""
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    below_sea = [0] * grid.size
    for dem in land_dems:
        for lat, lon, alt in zip(dem["lat"], dem["lon"], dem["alt"]):
            i = grid.cell_at(*proj(lon, lat))
            if i < 0:
                continue
            st = stats_all[i]
            st[0] += 1
            st[1] += alt
            st[2] += alt * alt
    for lat, lon, alt in zip(sea_dem["lat"], sea_dem["lon"], sea_dem["alt"]):
        i = grid.cell_at(*proj(lon, lat))
        if i < 0:
            continue
        if alt < 0:
            below_sea[i] += 1
        st = stats_all[i]
        st[0] += 1
        st[1] += alt
        st[2] += alt * alt

    def sea_share(i):
        return below_sea[i] / stats_all[i][0] if stats_all[i][0] else 0.0

    offsets = [(0.0, 0.0)] + [
        (0.6 * radius * math.cos(math.radians(60 * k - 30)), 0.6 * radius * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds = []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            if lake_idx.locate(x, y) >= 0:
                kinds.append("lake")
                continue
            lon, lat = proj.inverse(x, y)
            if modis_water(lon, lat):
                kinds.append("sea")
                continue
            if (s := dist_idx.locate(x, y)) >= 0:
                kinds.append(s)
            elif foreign_idx.locate(x, y) >= 0:
                kinds.append(FOREIGN)
            else:
                kinds.append("sea")
        land = [k for k in kinds if not isinstance(k, str)]
        m_all, _ = _mean_std(stats_all[i])
        tidal = kinds[0] == "sea" and m_all is not None and (m_all <= 0 or sea_share(i) >= TIDAL_SEA_SHARE)
        if len(land) * 2 > len(kinds) and not tidal:
            hk_cells = [k for k in land if k >= 0]
            n_foreign = len(land) - len(hk_cells)
            if len(hk_cells) > n_foreign or (len(hk_cells) == n_foreign and kinds[0] != FOREIGN):
                owner[i] = majority(hk_cells, kinds[0])
            else:
                owner[i] = FOREIGN
            water[i] = LAND
        else:
            wet = [k for k in kinds if isinstance(k, str)]
            above_sea = m_all is not None and m_all > 0
            lakeish = "lake" in wet and (above_sea or majority(wet, kinds[0] if kinds[0] in wet else "lake") == "lake")
            water[i] = LAKE if lakeish else OCEAN

    # Sliver fix: district and Natural Earth outlines don't meet exactly at the border, leaving water hexes on
    # land; and the 500 m MODIS raster now and then calls land water. A non-lake water hex whose elevation mean
    # is above sea level becomes land when it sits in a border gap, or when its water body is a small isolated
    # pocket (MODIS misread). It takes its land neighbours' majority.
    # The water-body size is what keeps the fix out of the harbours: a hex in Victoria Harbour or any channel
    # belongs to a body that opens into the open sea (thousands of hexes), while a sliver or a misread pocket
    # is a handful of hexes surrounded by land. Filling by "4 land neighbours" alone would dam up the harbour
    # (in a 1-2 km channel almost every neighbour is land) and close it between Kowloon and Hong Kong Island.
    body_of: dict[int, int] = {}
    body_size: dict[int, int] = {}
    for i in range(grid.size):
        if water[i] == LAND or i in body_of:
            continue
        stack = [i]
        body_of[i] = i
        n = 0
        while stack:
            u = stack.pop()
            n += 1
            for v in grid.neighbours(u):
                if water[v] != LAND and v not in body_of:
                    body_of[v] = i
                    stack.append(v)
        body_size[i] = n
    SLIVER_BODY_MAX = 4  # hexes in a water body still treated as a pocket / misread, not open water
    slivers = []
    for i in range(grid.size):
        if water[i] != OCEAN:
            continue
        m, _ = _mean_std(stats_all[i])
        land_nb = [owner[j] for j in grid.neighbours(i) if water[j] == LAND]
        border = FOREIGN in land_nb and any(o >= 0 for o in land_nb)
        if m is not None and m > 0 and sea_share(i) < TIDAL_SEA_SHARE and (border or body_size[body_of[i]] <= SLIVER_BODY_MAX):
            slivers.append((i, Counter(land_nb).most_common(1)[0][0]))
    for i, o in slivers:
        owner[i], water[i] = o, LAND
    print(f"    {len(slivers)} sliver water hexes turned into land (r={radius:g} km grid)")
    return owner, water, stats_all, below_sea


def flat(pts, nd: int = 1) -> list:
    return [round(v, nd) for p in pts for v in p]


def build() -> None:
    bounds = load_interim("hk_boundaries")
    ne = load_interim("natural_earth")
    land_dem = load_interim("hk_dtm")
    srtm = load_interim("srtm")
    sea_dem = load_interim("gebco")
    lc = load_interim("hk_landcover")
    osm = load_interim("hk_osm")

    districts = sorted(bounds["districts"], key=lambda d: d["code"])
    codes = [d["code"] for d in districts]
    if codes != hk.codes():
        raise ValueError(f"world: district codes {codes} != core/hk {hk.codes()}")
    didx = {c: k for k, c in enumerate(codes)}

    proj = hk_projection()
    width, height = MAP_WIDTH_KM, MAP_HEIGHT_KM
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km")

    def shape(rings):
        return Shape([[proj(lon, lat) for lon, lat in r] for r in rings])

    dist_idx = ShapeIndex([shape(d["rings"]) for d in districts], cell_km=5.0)
    foreign_idx = ShapeIndex([shape(c["rings"]) for c in ne["countries"]], cell_km=20.0)
    lake_shapes = [shape(l["rings"]) for l in osm["lakes"]]
    lake_idx = ShapeIndex(lake_shapes, cell_km=2.0)

    # --- elevation statistics per hex (land side) -------------------------------------------------------
    # The Lands Department DTM (100 m sample) is the land DEM; SRTM (150 m) fills in the neighbouring
    # mainland, which the territory-wide DTM does not cover, and any other hex it has no sample for; GEBCO
    # (15 arc-second) supplies sea depth and fills gaps. The ownership verdicts (and the all-sample stats
    # they need) come from rasterise_ownership below.
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]
    below_sum = [0.0] * grid.size
    # Slope / aspect arrive per sample (the sources measure them on their own 5 m / 30 m lattices). The hex
    # keeps the mean slope and the slope-weighted mean uphill direction, which is what makes a ridge flank read
    # as lit from the north-west instead of cancelling out against the opposite flank.
    slope_sum = [0.0] * grid.size
    sin_sum = [0.0] * grid.size
    cos_sum = [0.0] * grid.size
    slope_n = [0] * grid.size

    def add_land_sample(i: int, alt: float, slope: int | None, aspect: int | None) -> None:
        st = stats_land[i]
        st[0] += 1
        st[1] += alt
        st[2] += alt * alt
        samples_land[i].append(alt)
        if slope:
            r = math.radians(aspect or 0)
            slope_sum[i] += slope
            sin_sum[i] += slope * math.sin(r)
            cos_sum[i] += slope * math.cos(r)
            slope_n[i] += 1

    def samples(dem):
        return zip(dem["lat"], dem["lon"], dem["alt"],
                   dem.get("slope") or [None] * len(dem["lat"]),
                   dem.get("aspect") or [None] * len(dem["lat"]))

    for lat, lon, alt, sl, asp in samples(land_dem):
        i = grid.cell_at(*proj(lon, lat))
        if i < 0 or alt < LAND_MIN_ALT_M:
            continue
        add_land_sample(i, alt, sl, asp)
    covered = [st[0] > 0 for st in stats_land]  # hexes the DTM speaks for
    for lat, lon, alt, sl, asp in samples(srtm):
        i = grid.cell_at(*proj(lon, lat))
        if i < 0 or alt < LAND_MIN_ALT_M or covered[i]:
            continue
        add_land_sample(i, alt, sl, asp)
    for lat, lon, alt in zip(sea_dem["lat"], sea_dem["lon"], sea_dem["alt"]):
        if alt < 0:
            i = grid.cell_at(*proj(lon, lat))
            if i >= 0:
                below_sum[i] += alt

    ow_rows, ow_legend = lc["rows"], lc["legend"]
    ow_lon0, ow_lat0, ow_dlon, ow_dlat = lc["lon0"], lc["lat0"], lc["dlon"], lc["dlat"]
    ow_ncols, ow_nrows = lc["cols"], len(ow_rows)
    ow_groups = lc["groups"]

    def modis_water(lon: float, lat: float) -> bool:
        col = round((lon - ow_lon0) / ow_dlon)
        row = round((lat - ow_lat0) / ow_dlat)
        if not (0 <= col < ow_ncols and 0 <= row < ow_nrows):
            return False
        ch = ow_rows[row][col]
        return ow_groups.get(str(ow_legend.get(ch, 0)), "nodata") == "water"

    owner, water, stats_all, below_sea = rasterise_ownership(
        grid, HEX_RADIUS_KM, proj, (land_dem, srtm), sea_dem, dist_idx, foreign_idx, lake_idx, modis_water)

    # Sub-hex network grid (see NETWORK_HEX_RADIUS_KM): the network layer's vertex verdicts.
    net_grid = HexGrid.covering(width, height, NETWORK_HEX_RADIUS_KM)
    net_owner, net_water, _, _ = rasterise_ownership(
        net_grid, NETWORK_HEX_RADIUS_KM, proj, (land_dem, srtm), sea_dem, dist_idx, foreign_idx, lake_idx, modis_water)
    print(f"    network grid {net_grid.cols}×{net_grid.rows} = {net_grid.size} hexes of {NETWORK_HEX_RADIUS_KM:g} km")

    # --- elevation, water depth classes and relief -------------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size
    depth = [-1] * grid.size  # DEPTH_TABLE id for sea hexes, -1 for land and lakes
    valley_floor = 0
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            m, sd = _mean_std(stats_land[i])
            if m is None:
                m, sd = _mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue  # elev 0, flat
            elev[i] = round(m)
            relief[i] = classify_relief(max(m, 0.0), sd)
            if relief[i] in (HILLS, MOUNTAINS) and is_valley_floor(samples_land[i]):
                relief[i] -= 1
                valley_floor += 1
            if samples_land[i]:
                elev_max[i] = min(9000, max(0, round(max(samples_land[i]))))
        else:
            m, _ = _mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land else OCEAN
            if water[i] in (OCEAN, COAST):
                depth[i] = depth_band(elev[i])
    print(f"    {no_elev} hexes without elevation samples; {valley_floor} valley-floor hexes eased one relief class")
    print("    sea depth bands: " + ", ".join(f"{d['name']} {depth.count(d['id'])}" for d in DEPTH_TABLE))

    # --- hillshade from the DTM slope ---------------------------------------------------------------------
    # Mean slope along the slope-weighted mean uphill direction. Water and sample-less hexes stay 0 (flat).
    shade = [0] * grid.size
    slope_hex = [0] * grid.size
    for i in range(grid.size):
        if not slope_n[i]:
            continue
        mean_slope = slope_sum[i] / slope_n[i]
        ax, ay = sin_sum[i] / slope_sum[i], cos_sum[i] / slope_sum[i]
        norm = math.hypot(ax, ay) or 1.0
        slope_hex[i] = round(mean_slope)
        shade[i] = hillshade(mean_slope * ax / norm, mean_slope * ay / norm)
    lit = [s for i, s in enumerate(shade) if water[i] == LAND and s]
    if lit:
        mean_abs = sum(abs(s) for s in lit) // len(lit)
        print(f"    hillshade from {len(lit)} land hexes (shade {min(lit)}..{max(lit)}, mean |{mean_abs}|)")
    else:
        print("    hillshade: no land hex with non-zero shade (no usable DEM slope)")

    # --- land cover from hk_landcover (lon/lat raster) ----------------------------------------------------
    rows, legend = lc["rows"], lc["legend"]
    groups = lc["groups"]
    group_of_char = {ch: groups.get(str(code), "nodata") for ch, code in legend.items()}
    lon0, lat0, dlon, dlat = lc["lon0"], lc["lat0"], lc["dlon"], lc["dlat"]
    ncols, nrows = lc["cols"], len(rows)
    lattice = hex_lattice(HEX_RADIUS_KM, COVER_STEP_KM)
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT}
    no_cover = 0
    for i in range(grid.size):
        if water[i] != LAND:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        lo_c, la_c = proj.inverse(cx, cy)
        lo_x, la_x = proj.inverse(cx + 0.05, cy)
        lo_y, la_y = proj.inverse(cx, cy + 0.05)
        a, b, c_, d = (lo_x - lo_c) / 0.05, (lo_y - lo_c) / 0.05, (la_x - la_c) / 0.05, (la_y - la_c) / 0.05
        counts: Counter = Counter()
        for ox, oy in lattice:
            lon = lo_c + a * ox + b * oy
            lat = la_c + c_ * ox + d * oy
            col, row = round((lon - lon0) / dlon), round((lat - lat0) / dlat)
            if 0 <= col < ncols and 0 <= row < nrows:
                counts[group_of_char.get(rows[row][col], "nodata")] += 1
        land_pts = sum(n for g, n in counts.items() if g not in NOT_LAND)
        cover[i] = dominant_cover(counts, land_pts)
        if owner[i] < 0:
            continue  # foreign land: cover (fogged) but no shares
        if not land_pts:
            no_cover += 1
            continue
        for k, members in PCT.items():
            pct[k][i] = round(100 * sum(counts[m] for m in members) / land_pts)
    print(f"    {len(lattice)} land-cover points per hex; {no_cover} HK hexes without land-cover samples; "
          f"urban hexes {sum(1 for i in range(grid.size) if owner[i] >= 0 and cover[i] == URBAN_ID)}")

    # --- rivers (from hk_osm, already clipped to HK and simplified) ----------------------------------------
    rivers = []
    for r in osm["rivers"]:
        pts = [proj(lon, lat) for lon, lat in r["line"]]
        parts = clip_polyline(pts, width, height)
        if not parts:
            continue
        for piece in parts:
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < 0.3:
                continue
            rivers.append({"name": r.get("name"), "name_en": r.get("name_en"), "rank": 1,
                           "pts": flat(simplify(piece, 0.4), 2)})
    rivers.sort(key=lambda r: (r["name"] or "~", r["name_en"] or ""))
    print(f"    {len(rivers)} river pieces, {len(osm['rivers'])} source lines")

    # --- reservoir / lake label anchors ---------------------------------------------------------------------
    lakes = []
    lake_cells: dict[int, list[int]] = {}
    for i in range(grid.size):
        if water[i] == LAKE:
            k = lake_idx.locate(*grid.center(*grid.col_row(i)))
            if k >= 0:
                lake_cells.setdefault(k, []).append(i)
    for k, cells in lake_cells.items():
        src = osm["lakes"][k]
        name = src.get("name") or src.get("name_en")
        if not name:
            continue
        pts = [grid.center(*grid.col_row(i)) for i in cells]
        mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        best = min(pts, key=lambda p: math.dist(p, (mx, my)))
        lakes.append({"name": name, "name_en": src.get("name_en"), "x": round(best[0], 2), "y": round(best[1], 2),
                      "cells": len(cells)})
    lakes.sort(key=lambda l: -l["cells"])
    print(f"    {len(lakes)} named reservoirs/lakes on the map: {[l['name'] for l in lakes[:8]]}")

    boundary = {"undefined": [], "sections": [], "note": BOUNDARY_NOTE}

    cover_table = [{"id": 0, "key": "none", "name": "無", "rule": "水域，或沒有土地覆蓋陸地採樣點。"}] + [
        {"id": cid, "key": key, "name": name, "color": color, "groups": grp, "rule": rule}
        for cid, key, name, color, grp, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "depth": DEPTH_TABLE,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE},
    }
    states_out = []
    for d in districts:
        name_zh, name_en, region = hk.DISTRICTS[d["code"]]
        states_out.append({"fips": d["code"], "abbr": name_zh, "name": name_zh, "full": name_zh,
                           "name_en": name_en, "region": region, "kind": hk.KIND, "kind_label": hk.KIND_LABEL})
    write_web(
        "world.json",
        {
            "version": VERSION,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": proj.margin,
            "projection": proj.to_dict(),
            "owner": owner,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "depth": depth,
            "shade": shade,
            "slope": slope_hex,
            "tables": tables,
            "states": states_out,
            "rivers": rivers,
            "lakes": lakes,
            "boundary": boundary,
            "notice": NOTICE,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "states": codes,
            "water": water,
            "cover": cover,
            "pct": pct,
            # sub-hex grid for the network layer's vertex verdicts (25% finer than the terrain grid)
            "net_grid": net_grid.to_dict(),
            "net_owner": net_owner,
            "net_water": net_water,
        },
    )
    sizes = Counter(owner)
    print("    land hexes per district: " + ", ".join(f"{codes[k]} {sizes[k]}"
                                                      for k in sorted(range(len(codes)), key=lambda k: -sizes[k])))
    print(f"    HK land {sum(v for k, v in sizes.items() if k >= 0)}, foreign {sizes[FOREIGN]}, water {sizes[WATER]}")


# --- builder check (pipeline/check.py part 3) ----------------------------------------------------------------


def is_production_grid(g) -> bool:
    """True for the fixed HK frame's grid; test fixtures use tiny synthetic grids."""
    want = HexGrid.covering(MAP_WIDTH_KM, MAP_HEIGHT_KM, HEX_RADIUS_KM)
    return isinstance(g, dict) and (g.get("cols"), g.get("rows"), g.get("radius")) == (want.cols, want.rows, want.radius)


def check(web_dir: Path) -> list[tuple[str, str]]:
    """HK-specific checks of world.json v1 (the generic shape checks live in pipeline/check.py)."""
    import json

    p = Path(web_dir) / "world.json"
    if not p.exists():
        return [("NOTE", "world.json missing (run: uv run python -m pipeline build world)")]
    w = json.loads(p.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    if w.get("version") != VERSION:
        return [("FAIL", f"world.json version {w.get('version')!r}, expected {VERSION}")]
    if not is_production_grid(w.get("grid")):
        return [("NOTE", f"world.json grid {w.get('grid')} is not the production frame: territory checks skipped")]
    codes = [s.get("fips") for s in w.get("states", [])]
    if codes != hk.codes():
        out.append(("FAIL", f"world.json states must be the 18 district codes in order, got {len(codes)}"))
    owner = w.get("owner") or []
    sizes = Counter(owner)
    missing = [codes[k] for k in range(len(codes)) if not sizes.get(k)]
    if missing:
        out.append(("FAIL", f"districts without any land hex: {missing}"))
    else:
        out.append(("PASS", f"all {len(codes)} districts own land hexes"))
    # terrain sources (Lands Department DTM + GEBCO): the summit and the land coverage must not drift.
    elev_max = w.get("elev_max") or []
    elev = w.get("elev") or []
    peak = max(elev_max) if elev_max else 0
    if 950 <= peak <= 960:
        out.append(("PASS", f"terrain: highest sample {peak} m (Tai Mo Shan 957 m)"))
    else:
        out.append(("WARN", f"terrain: highest sample {peak} m, expected 950–960 m (DTM source?)"))
    land = [i for i, o in enumerate(owner) if o >= 0]
    no_sample = sum(1 for i in land if i < len(elev_max) and elev_max[i] == 0)
    if no_sample <= max(10, len(land) // 200):
        out.append(("PASS", f"terrain: {len(land) - no_sample}/{len(land)} land hexes have a land sample"))
    else:
        out.append(("WARN", f"terrain: {no_sample}/{len(land)} land hexes without a land sample (DTM mask?)"))
    too_high = [i for i in land if i < len(elev) and elev[i] > 1000]
    if too_high:
        out.append(("FAIL", f"terrain: {len(too_high)} land hexes above 1000 m (Hong Kong's highest is 957 m)"))
    else:
        out.append(("PASS", "terrain: no land hex above 1000 m"))
    depth = w.get("depth") or []
    water = w.get("water") or []
    sea_bands = Counter(depth[i] for i in range(min(len(depth), len(water))) if water[i] in (1, 2) and depth[i] >= 0)
    if not sea_bands:
        out.append(("WARN", "terrain: no sea depth bands in world.json"))
    else:
        out.append(("PASS", "terrain: depth bands " + " / ".join(f"{k}: {sea_bands[k]}" for k in sorted(sea_bands))))
    shade = w.get("shade") or []
    shady = sum(1 for i in land if i < len(shade) and abs(shade[i]) >= 20)
    if shady > len(land) // 4:
        out.append(("PASS", f"terrain: hillshade from the DTM slope ({shady} land hexes with |shade| ≥ 20)"))
    else:
        out.append(("WARN", f"terrain: only {shady} land hexes carry a DTM hillshade"))
    big = sorted(range(len(codes)), key=lambda k: -sizes.get(k, 0))[:3]
    if {codes[k] for k in big} != {"T", "S", "R"}:  # Islands / Kwai Tsing? — calibrated below from real data
        out.append(("NOTE", f"largest districts by hexes: {[codes[k] for k in big]}"))
    if not w.get("boundary", {}).get("note"):
        out.append(("FAIL", "world.json boundary needs the border note"))
    notice = w.get("notice") or {}
    if not notice.get("text") or not notice.get("boundary"):
        out.append(("FAIL", "world.json notice must carry the study-use notice and the boundary sources"))
    proj = w.get("projection") or {}
    if not all(k in proj for k in ("min_x", "max_y", "margin", "lon0", "lat0")):
        out.append(("FAIL", "world.json projection must carry min_x, max_y, margin, lon0, lat0"))
    named_zh = {r.get("name") for r in w.get("rivers", [])}
    named_en = {r.get("name_en") for r in w.get("rivers", [])}
    if not w.get("rivers"):
        out.append(("FAIL", "world.json rivers: no rivers on the map"))
    elif not (any("城門河" in (n or "") for n in named_zh) or any("Shing Mun" in (n or "") for n in named_en)):
        out.append(("WARN", "no 城門河 / Shing Mun River among the mapped rivers"))
    else:
        out.append(("PASS", f"rivers on the map: {len(w['rivers'])} pieces"))
    lake_names = {l.get("name") for l in w.get("lakes", [])}
    if not ({"船灣淡水湖", "Plover Cove"} & lake_names or any("Plover" in (n or "") for n in lake_names)):
        out.append(("WARN", f"no Plover Cove / 船灣淡水湖 among the mapped reservoirs: {sorted(lake_names)[:8]}"))
    else:
        out.append(("PASS", f"reservoirs/lakes labelled: {len(w.get('lakes') or [])}"))
    return out