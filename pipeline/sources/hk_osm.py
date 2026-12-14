"""Hong Kong's rail, roads, rivers, reservoirs, runways, port areas and country-park boundaries from OpenStreetMap.

OSM is the only open, map-scale source for HK's transport network and its country-park boundaries (the
Agriculture, Fisheries and Conservation Department publishes park statistics but its boundary files sit behind
the CSDI portal, which has no open download API). This source queries the public Overpass API (no key), the
same way chinaciv's cn_rail_roads did for China — one small area, so one query per element group instead of
tiling:

  1. ways:    railway=rail|light_rail|tram; highway=motorway|trunk|primary|secondary|tertiary|
              tertiary_link (ROAD_CLASSES_QUERY; + unclassified/residential when INCLUDE_MINOR_ROADS);
              waterway=river, natural=water, aeroway=runway, landuse=port
     nodes:   railway=station|halt — the MTR / light-rail station dots drawn on the lines
  2. relations: boundary=national_park — the country parks, special areas, marine parks, the UNESCO Global
              Geopark and the restricted areas, all tagged with AFCD/Country and Marine Parks Authority
              operator metadata and Wikidata ids in OSM.
  3. relations: natural=water (water=reservoir|lake) and landuse=port over the whole frame — HK's large
              reservoirs and container terminals are mapped as multipolygon relations, which the
              quadrant way queries miss.
  4. whole-frame: ways tagged route=ferry — the cross-harbour, outlying-island and cross-boundary ferry
              routes. These run over water, so they are clipped to the frame rather than to the district
              land boundary (see below).
     whole-frame: nwr tagged border_control=yes plus names containing 管制站 / 港珠澳大橋香港口岸 — the
              eight cross-boundary control points. The public query returns many fragments of each
              compound (car kiosks, shops, bus stops); the process step keeps one representative point
              per control point from a curated roster (BORDER_POINTS).

Mirrors are tried in order (maps.mail.ru, overpass.osm.ch, overpass.private.coffee, overpass.kumi.systems);
overpass-api.de bans this network. Note: maps.mail.ru uses a HARICA TLS root that some Python CA bundles
lack (macOS); if fetch reports CERTIFICATE_VERIFY_FAILED, point SSL_CERT_FILE at a bundle with the system
roots, e.g. `security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain >
roots.pem`. Node queries (the stations chunk) are heavy: mail.ru 504s them, overpass.osm.ch answers.

Process
  * The Home Affairs Department district-boundary file (downloaded into this source's own raw folder, so the
    module stays independent) is the clip mask: every line is cut to runs of points inside the 18 districts
    (border-crossing lines such as the East Rail Lok Ma Chau Spur end at the border); polygons and parks are
    kept when their centroid is inside. Mainland lines/parks inside the query box are therefore dropped.
  * Rail tiers: 0 heavy rail (railway=rail|subway — the MTR's underground tracks are subway ways, the East
    Rail is rail; usage test/industrial/military/tourism and disused/abandoned lines excluded),
    1 light rail (railway=light_rail, incl. the airport APM), 2 tram (railway=tram).
    Monorail/narrow-gauge lines are not queried. Peaks are not fetched: OSM maps HK's summits as nodes,
    and no builder consumes them (the terrain art draws massifs from elevation data alone).
  * Parallel duplicates (double track, dual carriageways) are NOT cut here: dropping points by proximity to an
    already-kept chain chopped every road in dense Kowloon at each interchange and approach (the network fell
    apart into ~80 fragments). Lines closer than the hex grid collapse onto the same hex link when the map
    builder rasterises them (link-pair dedupe), which removes true duplicates without breaking connectivity.
    Kept lines are simplified with Douglas–Peucker at 0.2 km tolerance (map km, equirectangular): the map
    draws roads and rail as true polylines (infrastructure.json v2), so the geometry keeps its curvature —
    interchanges, dual carriageways and harbour crossings — at roughly source resolution.
  * Crossings (harbour tunnels and bridges such as the Tuen Mun – Chek Lap Kok Tunnel or the
    Hong Kong–Zhuhai–Macao Bridge link road) are not tagged here: the map builder draws a link as a dashed
    crossing when one of its two hexes is water, which the cached Overpass geometry already implies.
  * Relation geometry is assembled from member ways (outer rings chained end to end; inner rings kept as
    holes). Parks whose area-weighted centroid falls outside HK (the Shenzhen parks inside the query box)
    are dropped. Park area is the shoelace area of the assembled rings in km².
  * Rivers: named waterway=river lines. Lakes: natural=water with water=reservoir/lake or a name, area
    ≥ 0.2 km² (ponds, fish culture zones, wastewater and drainage are not kept). A small documented
    name fix applies to both: four Sheung Shui-area rivers carry erroneous Indian river names in OSM
    (see BAD_RIVER_NAMES); the local Chinese name and the parenthesised local English name are kept.
  * `stats`: total km per class after deduplication, plus counts.

© OpenStreetMap contributors, ODbL 1.0. Coordinates are WGS-84 as published (not converted).
"""

from __future__ import annotations

import gzip
import json
import math
import re
import time
import urllib.parse
from collections import defaultdict

from ..core import paths

from ..core import fetch
from ..core.geo import Equirect, Shape, ShapeIndex, thin_ring
from ..core.source import Source, SourceInfo

HAD_URL = "https://www.had.gov.hk/psi/hong-kong-administrative-boundaries/hksar_18_district_boundary.json"
HAD_FILE = "had/hksar_18_district_boundary.json"
MIRRORS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.osm.ch/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
BBOX = (22.03, 113.69, 22.69, 114.64)  # south, west, north, east (degrees)
REQUEST_TIMEOUT = 300
ROUNDS = 8  # passes over all mirrors; the public instances are flaky (mail.ru 504s when overloaded)
SLEEPS = (30, 60, 120, 240, 480, 600, 600)  # seconds between passes

TOLERANCE_KM = 0.2
FERRY_TOLERANCE_KM = 0.1  # ferry routes are short curves between piers: keep more of their bend
DIGITS = 5
LAKE_MIN_KM2 = 0.2
# Road classes fetched: the four main ones plus tertiary / tertiary_link (the fifth road class on the map).
# INCLUDE_MINOR_ROADS (off by default) also carries unclassified / residential — a several-times-larger web
# the schematic map does not need; flip it to fetch the full local network.
INCLUDE_MINOR_ROADS = False
ROAD_CLASSES_QUERY = ("motorway", "trunk", "primary", "secondary", "tertiary", "tertiary_link") + \
                     (("unclassified", "residential") if INCLUDE_MINOR_ROADS else ())

# OSM editing error (2021, verified against the OSM API, e.g. way 229341596): four rivers of the
# Sheung Shui area carry Indian river names in their name tags (平原河 ≠ Ganges, 梧桐河 ≠ Indus,
# 石上河 ≠ Sutlej, 雙魚河 ≠ Beas). The local names are well documented and some elements even carry
# them in parentheses, so the cleaner keeps the Chinese prefix of the tag and the parenthesised
# local English name when present; a clean name:en (雙魚河 → Sheung Yue River) is kept as is.
BAD_RIVER_NAMES = ("River Ganges", "River Indus", "River Sutlej", "River Beas")

RAIL_BAD_USAGE = {"test", "industrial", "military", "tourism", "freight"}
TAGS = ("highway", "railway", "name", "name:en", "ref", "usage", "water", "waterway",
        "natural", "aeroway", "landuse", "operator", "wikidata", "disused", "abandoned",
        "protect_class", "boundary")
# Themes-park rafts are tagged route=ferry in OSM but are rides, not ferry services.
FERRY_BAD_NAME = re.compile(r"raft|tarzan|treehouse", re.I)
# The eight cross-boundary control points on the Hong Kong side (id, 繁中名, English name and the name
# fragments that identify their OSM elements). The Overpass answer also carries mainland checkpoints and
# dozens of fragments of each HK compound; only these canonical names are kept.
BORDER_POINTS = [
    ("lo_wu", "羅湖管制站", "Lo Wu Control Point",
     ("羅湖管制站", "Lo Wu Control Point")),
    ("lok_ma_chau_spur", "落馬洲支線管制站", "Lok Ma Chau Spur Line Control Point",
     ("落馬洲支線管制站", "Lok Ma Chau Spur Line Control Point")),
    ("lok_ma_chau", "落馬洲管制站", "Lok Ma Chau Control Point",
     ("落馬洲管制站", "Lok Ma Chau Control Point")),
    ("man_kam_to", "文錦渡管制站", "Man Kam To Control Point",
     ("文錦渡管制站", "Man Kam To Control Point")),
    ("sha_tau_kok", "沙頭角管制站", "Sha Tau Kok Control Point",
     ("沙頭角管制站", "Sha Tau Kok Control Point")),
    ("shenzhen_bay", "深圳灣管制站", "Shenzhen Bay Control Point",
     ("深圳灣管制站", "Shenzhen Bay Control Point")),
    ("heung_yuen_wai", "香園圍邊境管制站", "Heung Yuen Wai Boundary Control Point",
     ("香園圍邊境管制站", "Heung Yuen Wai Boundary Control Point")),
    ("hzmb", "港珠澳大橋香港口岸", "HZMB Hong Kong Port",
     ("港珠澳大橋香港口岸", "Hong Kong-Zhuhai-Macao Bridge Hong Kong Port")),
]

# degrees → km at HK latitude (equirectangular factors; refined per point where it matters)
KM_PER_DEG_LAT = 110.574
KM_PER_DEG_LON = 111.195


def overpass_query(bbox: tuple[float, float, float, float], kind: str) -> str:
    """Overpass QL for one chunk; bbox = (south, west, north, east); kind ∈ rail|roads|rest|parks|rels.
    Small queries: the public instances 504 on big geometry transfers, so each chunk carries few selectors."""
    b = f"({bbox[0]:g},{bbox[1]:g},{bbox[2]:g},{bbox[3]:g})"
    if kind == "parks":
        return (f"[out:json][timeout:240];(relation[\"boundary\"=\"national_park\"]{b};);"
                f"out geom;")
    if kind == "ferries":
        # Ferry routes are ways (route=ferry) over water. `out geom` gives the route geometry directly.
        return (f"[out:json][timeout:120];(way[\"route\"=\"ferry\"]{b};);"
                f"out geom;")
    if kind == "border":
        # Control-point compounds: the HK side is tagged border_control=yes, and the remaining points are
        # named 管制站 (or the HZMB port). `out center` is enough: one representative point per site.
        return (f"[out:json][timeout:120];("
                f"nwr[\"border_control\"=\"yes\"]{b};"
                f"nwr[\"name\"~\"管制站\"]{b};"
                f"nwr[\"name\"~\"港珠澳大橋香港口岸\"]{b};);"
                f"out tags center;")
    if kind == "rels":
        # Whole-box relations query: large reservoirs/lakes and port areas are often multipolygon
        # relations, which the per-quadrant way queries miss. Plain `out geom` keeps member geometry
        # and tags as published (no convert: relations have no own geom()).
        return (f"[out:json][timeout:240];"
                f"(relation[\"natural\"=\"water\"][\"water\"~\"^(reservoir|lake)$\"]{b};"
                f"relation[\"landuse\"=\"port\"]{b};);"
                f"out geom;")
    # convert property names containing ":" (e.g. name:en) must be quoted, or Overpass answers 400.
    conv = ",".join(f'"{k}"=t["{k}"]' for k in TAGS)
    if kind == "rail":
        # subway: the MTR's underground lines are tagged railway=subway on their track ways (the East Rail is
        # the exception, tagged railway=rail). Querying only rail|light_rail|tram silently lost every
        # underground line — Island Line, Tsuen Wan, Kwun Tong, Tung Chung, Airport Express, South Island,
        # Tseung Kwan O and Disneyland Resort — and left their stations as dots with no track under them.
        body = f'way["railway"~"^(rail|subway|light_rail|tram)$"]{b};'
    elif kind == "stations":
        # nodes carry no geometry: plain `out` with the converted tags (the map draws station dots on the lines).
        # Union of railway= and public_transport= : some snapshots tag interchange nodes (Admiralty, Central…)
        # with public_transport= only, and a railway=-only query silently loses them.
        body = (f'node["railway"~"^(station|halt)$"]{b};'
                f'node["public_transport"~"^(station|halt)$"]{b};')
    elif kind == "roads":
        body = f'way["highway"~"^({"|".join(ROAD_CLASSES_QUERY)})$"]{b};'
    else:  # rest: rivers, water, runways, ports
        body = (f'way["waterway"="river"]{b};'
                f'way["natural"="water"]{b};'
                f'way["aeroway"="runway"]{b};'
                f'way["landuse"="port"]{b};')
    if kind == "stations":
        # plain `out`: nodes keep lat/lon and their tags (a `convert W` would coerce them into ways and drop
        # the coordinates the station dots need)
        return f"[out:json][timeout:240];({body});out;"
    return (f"[out:json][timeout:240];({body});"
            f"convert W ::id=id(),{conv},::geom=geom();out geom;")


def chunks() -> list[tuple[str, tuple, str]]:
    """(rel path, bbox, kind) — the frame cut into four quadrants, each queried per element group.
    Small chunks succeed on the overloaded public instances where one big query 504s. The relations
    query (reservoirs/lakes and port areas as multipolygons) is small enough for the whole frame."""
    s0, w0, n1, e1 = BBOX
    sm, wm = (s0 + n1) / 2, (w0 + e1) / 2
    quads = [(s0, w0, sm, wm), (s0, wm, sm, e1), (sm, w0, n1, wm), (sm, wm, n1, e1)]
    out = []
    for i, bb in enumerate(quads):
        for kind in ("rail", "roads", "rest"):
            out.append((f"overpass/{kind}_q{i}.json", bb, kind))
        out.append((f"overpass/parks_q{i}.json", bb, "parks"))
    out.append(("overpass/rels.json", BBOX, "rels"))
    # one whole-frame chunk of station / halt nodes (a few hundred): fetched last and optional, so a flaky
    # mirror can never take the rail lines down with it
    out.append(("overpass/stations.json", BBOX, "stations"))
    # ferry routes and the cross-boundary control points: one small whole-frame query each
    out.append(("overpass/ferries.json", BBOX, "ferries"))
    out.append(("overpass/border.json", BBOX, "border"))
    return out


# The 98 heavy-rail MTR stations (English names), from Wikipedia's "List of MTR stations" (facts used as a
# completeness roster; the list itself is CC BY-SA). Stations on this roster are placed on the map even when
# the Overpass snapshot lost the line geometry under them.
MTR_ROSTER = [
    "Admiralty", "Exhibition Centre", "Hung Hom", "Mong Kok East", "Kowloon Tong", "Tai Wai", "Sha Tin",
    "Fo Tan", "Racecourse", "University", "Tai Po Market", "Tai Wo", "Fanling", "Sheung Shui", "Lo Wu",
    "Lok Ma Chau", "Whampoa", "Ho Man Tin", "Yau Ma Tei", "Mong Kok", "Prince Edward", "Shek Kip Mei",
    "Lok Fu", "Wong Tai Sin", "Diamond Hill", "Choi Hung", "Kowloon Bay", "Ngau Tau Kok", "Kwun Tong",
    "Lam Tin", "Yau Tong", "Tiu Keng Leng", "Tsuen Wan", "Tai Wo Hau", "Kwai Hing", "Kwai Fong", "Lai King",
    "Mei Foo", "Lai Chi Kok", "Cheung Sha Wan", "Sham Shui Po", "Jordan", "Tsim Sha Tsui", "Central",
    "Kennedy Town", "HKU", "Sai Ying Pun", "Sheung Wan", "Wan Chai", "Causeway Bay", "Tin Hau",
    "Fortress Hill", "North Point", "Quarry Bay", "Tai Koo", "Sai Wan Ho", "Shau Kei Wan", "Heng Fa Chuen",
    "Chai Wan", "Tung Chung", "Sunny Bay", "Tsing Yi", "Nam Cheong", "Olympic", "Kowloon", "Hong Kong",
    "AsiaWorld-Expo", "Airport", "Po Lam", "Hang Hau", "LOHAS Park", "Tseung Kwan O", "Wu Kai Sha",
    "Ma On Shan", "Heng On", "Tai Shui Hang", "Shek Mun", "City One", "Sha Tin Wai", "Che Kung Temple",
    "Hin Keng", "Kai Tak", "Sung Wong Toi", "To Kwa Wan", "East Tsim Sha Tsui", "Austin", "Tsuen Wan West",
    "Kam Sheung Road", "Yuen Long", "Long Ping", "Tin Shui Wai", "Siu Hong", "Tuen Mun", "Disneyland Resort",
    "South Horizons", "Lei Tung", "Wong Chuk Hang", "Ocean Park",
]


def _fix_bad_names(name, name_en):
    """(name, name_en) with the erroneous Indian-river tokens replaced by the local names (see
    BAD_RIVER_NAMES). Names without a bad token pass through unchanged."""
    blob = f"{name or ''} {name_en or ''}"
    if not any(bad in blob for bad in BAD_RIVER_NAMES):
        return name, name_en
    m = re.match(r"^[\u3400-\u9fff]+", name or "")
    fixed_name = m.group(0) if m else None
    fixed_en = None
    for cand in (name_en, name):
        if not cand or any(bad in cand for bad in BAD_RIVER_NAMES):
            continue
        fixed_en = cand
        break
    if fixed_en is None:
        pm = re.search(r"\(([^)]+)\)", name_en or name or "")
        if pm:
            fixed_en = pm.group(1).strip()
    return fixed_name, fixed_en


def _length_km(pts) -> float:
    return sum(math.hypot(x1 - x0, y1 - y0) for (x0, y0), (x1, y1) in zip(pts, pts[1:]))


def _dp(pts: list, tol: float) -> list:
    if len(pts) <= 2:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = pts[a], pts[b]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        best, idx = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / math.sqrt(l2) if l2 else math.hypot(px - ax, py - ay)
            if d > best:
                best, idx = d, i
        if best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(pts, keep) if k]


def _dp_km(eq, pts: list, tol_km: float) -> list:
    """Douglas–Peucker with a tolerance in map km: project the (lon, lat) line to equirect km, simplify
    there, then project back. _dp's tolerance is in the units of its input, so passing degree coords with
    a km tolerance would simplify at ~100 km (0.1° ≈ 11 km) and collapse short lines to their endpoints."""
    if len(pts) <= 2:
        return list(pts)
    return [eq.inverse(x, y) for x, y in _dp([eq(x, y) for x, y in pts], tol_km)]


def _assemble_rings(members: list[dict], role: str, tol: float = 2e-5) -> list[list]:
    """Chain member ways with the given role into closed rings (OSM relation geometry).

    OSM does not guarantee that member ways run in a consistent direction around the boundary, so a
    ring may need a way appended forwards at the tail, appended reversed at the tail, prepended
    forwards at the head or prepended reversed at the head — all four cases are tried at each step.
    Ways that cannot be chained into a closed loop (gappy source data) are dropped."""
    ways = []
    for m in members:
        if m.get("role") != role or m.get("type") != "way" or not m.get("geometry"):
            continue
        pts = [(round(g["lon"], DIGITS), round(g["lat"], DIGITS)) for g in m["geometry"]]
        if len(pts) >= 2:
            ways.append(pts)
    if not ways:
        return []
    by_start: dict = defaultdict(list)
    by_end: dict = defaultdict(list)
    for i, w in enumerate(ways):
        by_start[w[0]].append(i)
        by_end[w[-1]].append(i)
    used = [False] * len(ways)
    rings = []
    for i0 in range(len(ways)):
        if used[i0]:
            continue
        used[i0] = True
        ring = list(ways[i0])
        closed = False
        while not closed:
            grew = False
            # Tail, forwards: a way starting where the ring ends.
            for j in by_start.get(ring[-1], ()):
                if used[j]:
                    continue
                used[j] = True
                ring.extend(ways[j][1:])
                grew = True
                break
            # Tail, reversed: a way ending where the ring ends (its reverse continues the ring).
            if not grew:
                for j in by_end.get(ring[-1], ()):
                    if used[j]:
                        continue
                    used[j] = True
                    seg = ways[j]
                    ring.extend((seg[::-1] if seg[0] != seg[-1] else seg)[1:])
                    grew = True
                    break
            # Head, forwards: a way ending where the ring starts.
            if not grew:
                for j in by_end.get(ring[0], ()):
                    if used[j]:
                        continue
                    used[j] = True
                    ring = ways[j][:-1] + ring
                    grew = True
                    break
            # Head, reversed: a way starting where the ring starts.
            if not grew:
                for j in by_start.get(ring[0], ()):
                    if used[j]:
                        continue
                    used[j] = True
                    seg = ways[j]
                    ring = (seg[::-1] if seg[0] != seg[-1] else seg)[:-1] + ring
                    grew = True
                    break
            if ring[0] == ring[-1] and len(ring) >= 4:
                closed = True
                break
            if not grew:
                break
        if closed:
            rings.append(ring[:-1])  # drop the repeated closing point
    return rings


def _centroid(rings: list[list]) -> tuple[float, float]:
    """Area-weighted centroid of a ring bag (shoelace), in the rings' own units.

    Rings may be open or closed (the last point repeating the first): the wrap-around segment
    back to the start is always included, and a duplicate closing point contributes a zero edge."""
    a = sx = sy = 0.0
    for r in rings:
        ar = cx = cy = 0.0
        for (x0, y0), (x1, y1) in zip(r, r[1:] + [r[0]]):
            cross = x0 * y1 - x1 * y0
            ar += cross
            cx += (x0 + x1) * cross
            cy += (y0 + y1) * cross
        ar /= 2.0
        if abs(ar) > 1e-12:
            # Ring centroid is cx/(6·ar) (signed); weight it by the ring's area so holes and
            # multipart shapes average correctly.
            sx += cx / (6 * ar) * abs(ar)
            sy += cy / (6 * ar) * abs(ar)
            a += abs(ar)
    if a == 0:
        pts = [p for r in rings for p in r] or [(0, 0)]
        return (sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts))
    return sx / a, sy / a


def _ring_area_km2(ring: list, lat: float) -> float:
    """Shoelace area of a lon/lat ring in km² (equirectangular scaling at the ring's latitude).
    Open or closed ring (the wrap-around edge is always included)."""
    s = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + [ring[0]]):
        s += x0 * y1 - x1 * y0
    kx = KM_PER_DEG_LON * math.cos(math.radians(lat))
    return abs(s) / 2.0 * kx * KM_PER_DEG_LAT


class HkOsm(Source):
    info = SourceInfo(
        id="hk_osm",
        title="香港的鐵路、道路、河流、水塘、跑道、港口用地與郊野公園邊界（OpenStreetMap）",
        publisher="OpenStreetMap 貢獻者（經 Overpass API 提取）；裁剪依據民政事務總署區界檔案",
        homepage="https://www.openstreetmap.org/",
        license="© OpenStreetMap contributors，開放數據庫許可協議 ODbL 1.0",
        description="通過 Overpass API 提取 OpenStreetMap 中香港的鐵路（重型鐵路 railway=rail|subway／輕鐵／電車三級）、道路"
        "（motorway／trunk／primary／secondary／tertiary／tertiary_link）、河流、水塘與湖泊（含 multipolygon 關係形）、機場跑道、"
        "港口用地、route=ferry 渡輪航線，以及 boundary=national_park 的郊野公園、特別地區、海岸公園、世界地質公園與限制地區"
        "（OSM 附漁農自然護理署／郊野公園及海岸公園管理局的運營者標注與 Wikidata 編號）。另以 border_control=yes／名稱含"
        "「管制站」的地物整理出八個陸路邊境管制站（羅湖、落馬洲、落馬洲支線、文錦渡、沙頭角、深圳灣、香園圍、港珠澳大橋香港口岸）。"
        "所有陸上線形裁剪到 18 個區議會分區邊界（跨境線形如東鐵落馬洲支線止於邊境），渡輪航線則裁剪到香港範圍；"
        "平行重複線由地圖建構器自然合併，Douglas–Peucker 0.2 km 簡化（地圖以折線原形繪製道路與鐵路；渡輪 0.1 km）。"
        "僅作地圖示意，里程為概括後的近似值，不是官方統計。",
        used_for=["鐵路（heavy rail／輕鐵／電車）", "道路", "河流", "水塘與湖泊", "跑道", "港口用地",
                  "渡輪航線", "邊境管制站", "郊野公園等奇觀的數置"],
    )

    # --- fetch ---------------------------------------------------------------------------------

    def _query(self, rel: str, bbox: tuple, kind: str, force: bool, rounds: int | None = None) -> None:
        rounds = ROUNDS if rounds is None else rounds
        path = self.raw_dir / rel
        if path.exists() and not force:
            try:
                self._read(path)
                return
            except (ValueError, OSError, EOFError):
                self.discard(rel)
        q = overpass_query(bbox, kind)
        last = None
        for rnd in range(rounds):
            if rnd:
                wait = SLEEPS[min(rnd - 1, len(SLEEPS) - 1)]
                print(f"      all mirrors failed; waiting {wait}s (round {rnd + 1}/{rounds})")
                time.sleep(wait)
            for mirror in MIRRORS:
                # POST first (some instances reject long GET query strings with 400), then GET.
                for attempt in ("POST", "GET"):
                    try:
                        if attempt == "POST":
                            fetch.download(self.id, mirror, rel, force=True, timeout=REQUEST_TIMEOUT,
                                           headers={"Accept-Encoding": "gzip"}, expect_binary=True,
                                           data=("data=" + urllib.parse.quote(q)).encode())
                        else:
                            fetch.download(self.id, f"{mirror}?data={urllib.parse.quote(q)}", rel, force=True,
                                           timeout=REQUEST_TIMEOUT, headers={"Accept-Encoding": "gzip"},
                                           expect_binary=True)
                    except fetch.OfflineError:
                        raise
                    except Exception as exc:
                        print(f"      {mirror} {attempt}: {exc}")
                        last = exc
                        continue
                    try:
                        d = self._read(path)
                    except (ValueError, OSError, EOFError) as exc:
                        self.discard(rel)
                        last = exc
                        break  # runtime error inside Overpass: try the next mirror from scratch
                    else:
                        # a valid answer with zero elements means the query or the mirror lied: retry
                        if kind != "parks" and not d.get("elements"):
                            self.discard(rel)
                            last = ValueError(f"empty result for {rel}")
                            break
                        return
        raise RuntimeError(f"hk_osm: could not fetch {rel}: {last}")

    @staticmethod
    def _read(path) -> dict:
        raw = path.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        d = json.loads(raw)
        remark = (d.get("remark") or "").lower()
        if "error" in remark or "elements" not in d:
            raise ValueError(f"Overpass error: {remark[:120]}")
        return d

    def fetch(self, force: bool = False) -> None:
        self.download(HAD_URL, HAD_FILE, force=force)
        for rel, bb, kind in chunks():
            if kind in ("stations", "ferries", "border"):
                # optional: a few hundred nodes / a small whole-frame answer; if every mirror is down the
                # map loses its station dots, ferry routes or control points, not its rail and road lines
                try:
                    self._query(rel, bb, kind, force, rounds=3)
                except RuntimeError as exc:
                    print(f"    ! {kind} chunk skipped (Overpass mirrors unavailable): {exc}")
                continue
            self._query(rel, bb, kind, force)

    # --- process ---------------------------------------------------------------------------------

    def _clip_index(self) -> ShapeIndex:
        feats = json.loads((self.raw_dir / HAD_FILE).read_text(encoding="utf-8"))["features"]
        rings = []
        for f in feats:
            g = f.get("geometry")
            if not g:
                continue  # a null-geometry placeholder row must not crash the clip mask
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            for poly in polys:
                rings.extend(poly)
        # Shape takes a bag of rings (even-odd handles holes); one district ring per shape.
        return ShapeIndex([Shape([thin_ring(r, 0.002)]) for r in rings], cell_km=5.0)

    def process(self) -> dict:
        way_files = sorted(p for p in (self.raw_dir / "overpass").glob("*_q*.json") if not p.name.startswith("parks"))
        park_files = sorted((self.raw_dir / "overpass").glob("parks_q*.json"))
        rel_file = self.raw_dir / "overpass" / "rels.json"
        if not way_files or not park_files:
            raise FileNotFoundError("hk_osm: no Overpass chunks cached – run: uv run python -m pipeline fetch hk_osm")
        elements, park_elements, rel_elements = [], [], []
        osm_bases = set()
        for p in way_files:
            d = self._read(p)
            osm_bases.add((d.get("osm3s") or {}).get("timestamp_osm_base"))
            elements.extend(d.get("elements") or [])
        for p in park_files:
            d = self._read(p)
            osm_bases.add((d.get("osm3s") or {}).get("timestamp_osm_base"))
            park_elements.extend(d.get("elements") or [])
        if rel_file.exists():
            d = self._read(rel_file)
            osm_bases.add((d.get("osm3s") or {}).get("timestamp_osm_base"))
            rel_elements = d.get("elements") or []
        ways_d = {"elements": elements}
        parks_d = {"elements": park_elements}
        rels_d = {"elements": rel_elements}
        osm_base = max((b for b in osm_bases if b), default=None)
        clip = self._clip_index()
        eq = Equirect()

        def inside(lon: float, lat: float) -> bool:
            return clip.locate(lon, lat) >= 0

        def clip_line(coords):
            """Keep runs of consecutive points inside HK; return list of runs (≥2 points)."""
            runs, cur = [], []
            for lon, lat, *_ in coords:
                if inside(lon, lat):
                    cur.append((lon, lat))
                else:
                    if len(cur) >= 2:
                        runs.append(cur)
                    cur = []
            if len(cur) >= 2:
                runs.append(cur)
            return runs

        def clip_frame(coords):
            """Keep runs of consecutive points inside the query frame (ferry routes run over water, so the
            district land mask would erase them). A cross-boundary route keeps its HK-side run."""
            runs, cur = [], []
            for lon, lat in coords:
                if BBOX[0] - 0.02 <= lat <= BBOX[2] + 0.02 and BBOX[1] - 0.02 <= lon <= BBOX[3] + 0.02:
                    cur.append((lon, lat))
                else:
                    if len(cur) >= 2:
                        runs.append(cur)
                    cur = []
            if len(cur) >= 2:
                runs.append(cur)
            return runs

        rail: dict[int, list] = defaultdict(list)
        roads: dict[str, list] = defaultdict(list)
        rivers, lakes, runways, ports = [], [], [], []
        # station / halt nodes come from their own optional chunk: a missing file means no dots, not no lines.
        # Only nodes actually tagged railway=station|halt become dots: the public_transport= union in the
        # query also answers bus stations and minibus termini, which are not rail stops.
        stations: list[dict] = []
        seen_stations: set[tuple] = set()
        stations_file = self.raw_dir / "overpass" / "stations.json"
        if stations_file.exists():
            try:
                for e in self._read(stations_file).get("elements") or []:
                    t = e.get("tags") or {}
                    if t.get("railway") not in ("station", "halt"):
                        continue
                    name, name_en = t.get("name"), t.get("name:en")
                    lon, lat = e.get("lon"), e.get("lat")
                    if lon is None or lat is None or not (name or name_en):
                        continue
                    key = ((name or name_en).strip(), round(float(lon), 5), round(float(lat), 5))
                    if key in seen_stations or not inside(key[1], key[2]):
                        continue
                    seen_stations.add(key)
                    stations.append({"name": name, "name_en": name_en,
                                     "lon": round(float(lon), 5), "lat": round(float(lat), 5)})
            except (ValueError, OSError, EOFError) as exc:
                print(f"    ! stations chunk unreadable, no station dots: {exc}")
        # supplement: roster stations the mirror snapshots lost, geocoded and vendored under data/raw/hk_osm/
        # (Nominatim first — the OSM name index; Google Maps where Nominatim has no answer). Same shape,
        # matched by name against the OSM set above; first file wins.
        n_supp = 0
        for supp_name, supp_src in (("stations_nominatim.json", "nominatim"),
                                    ("stations_wikidata.json", "wikidata"),
                                    ("stations_google.json", "google-maps")):
            supp_file = paths.VENDOR / supp_name
            if not supp_file.exists():
                continue
            try:
                have = {(s.get("name_en") or s.get("name") or "").strip().casefold() for s in stations}
                for s in json.loads(supp_file.read_text(encoding="utf-8")):
                    name, name_en = s.get("name"), s.get("name_en")
                    if (name_en or name or "").strip().casefold() in have:
                        continue
                    # frame bbox, not the district clip: supplement stations sit on district boundaries
                    # (Choi Hung falls in a Wong Tai Sin notch) and the roster queries are HK-only anyway
                    if not (BBOX[0] <= s["lat"] <= BBOX[2] and BBOX[1] <= s["lon"] <= BBOX[3]):
                        continue
                    stations.append({"name": name, "name_en": name_en,
                                     "lon": round(float(s["lon"]), 5), "lat": round(float(s["lat"]), 5),
                                     "supplement": supp_src})
                    have.add((name_en or name or "").strip().casefold())
                    n_supp += 1
            except (ValueError, OSError, KeyError) as exc:
                print(f"    ! {supp_name} unreadable: {exc}")
        if n_supp:
            print(f"    + {n_supp} roster stations supplemented (Nominatim / Google Maps)")
        # flag the curated roster so the builder places them even where the mirror snapshots lost the
        # line geometry under them (island lines etc.): names from Wikipedia's List of MTR stations (facts)
        roster = {n.casefold() for n in MTR_ROSTER}
        n_roster = 0
        for s in stations:
            if (s.get("name_en") or s.get("name") or "").strip().casefold() in roster:
                s["roster"] = True
                n_roster += 1
        print(f"    {n_roster} roster stations flagged")
        # --- ferry routes (whole-frame chunk; may be absent in an older cache) -----------------------
        ferries: list[dict] = []
        ferry_file = self.raw_dir / "overpass" / "ferries.json"
        if ferry_file.exists():
            try:
                for e in self._read(ferry_file).get("elements") or []:
                    t = e.get("tags") or {}
                    if t.get("route") != "ferry":
                        continue
                    name, name_en = t.get("name"), t.get("name:en")
                    label = name or name_en
                    if not label or FERRY_BAD_NAME.search(label):
                        continue
                    geom = e.get("geometry") or []
                    coords = [(float(g["lon"]), float(g["lat"])) for g in geom
                              if g.get("lon") is not None and g.get("lat") is not None]
                    # Mainland–mainland routes (Zhuhai, Macau, Shenzhen) cross the query frame but touch no
                    # HK district land: keep HK services and cross-boundary routes that call at an HK pier.
                    if not any(inside(lon, lat) for lon, lat in coords):
                        continue
                    for run in clip_frame(coords):
                        simplified = _dp_km(eq, run, FERRY_TOLERANCE_KM)
                        if len(simplified) >= 2:
                            ferries.append({"name": name, "name_en": name_en,
                                            "line": [[round(x, DIGITS), round(y, DIGITS)] for x, y in simplified]})
            except (ValueError, OSError, EOFError) as exc:
                print(f"    ! ferry chunk unreadable, no ferry routes: {exc}")
        else:
            print("    ! no ferry chunk cached (run: uv run python -m pipeline fetch hk_osm)")

        # --- border control points (whole-frame chunk; may be absent in an older cache) ---------------
        border_best: dict[str, tuple] = {}
        border_file = self.raw_dir / "overpass" / "border.json"
        if border_file.exists():
            try:
                for e in self._read(border_file).get("elements") or []:
                    t = e.get("tags") or {}
                    name = (t.get("name") or t.get("name:en") or "").strip()
                    if not name:
                        continue
                    # the name query also answers bus/minibus routes that *mention* a control point in their
                    # itinerary, and bus stops; only the control-point compounds themselves are wanted
                    if t.get("route") or t.get("highway") or t.get("public_transport") or t.get("railway"):
                        continue
                    hit = next(((pid, zh, en) for pid, zh, en, tokens in BORDER_POINTS
                                if any(tok in name for tok in tokens)), None)
                    if hit is None:
                        continue
                    c = e.get("center") or {}
                    lon = c.get("lon", e.get("lon"))
                    lat = c.get("lat", e.get("lat"))
                    if lon is None or lat is None:
                        continue
                    # prefer a relation (the compound) to a way to a node, then an exact title, then a
                    # site actually tagged border_control=yes, then the shortest (least qualified) name
                    rank = ({"relation": 0, "way": 1, "node": 2}.get(e.get("type"), 3),
                            0 if name.startswith(hit[1]) or name.startswith(hit[2]) else 1,
                            0 if t.get("border_control") == "yes" else 1,
                            len(name))
                    prev = border_best.get(hit[0])
                    if prev is None or rank < prev[0]:
                        border_best[hit[0]] = (rank, {
                            "id": hit[0], "name": hit[1], "name_en": hit[2],
                            "lon": round(float(lon), 5), "lat": round(float(lat), 5),
                            "osm_type": e.get("type"), "osm_id": e.get("id"),
                        })
            except (ValueError, OSError, EOFError) as exc:
                print(f"    ! border chunk unreadable, no control points: {exc}")
        else:
            print("    ! no border chunk cached (run: uv run python -m pipeline fetch hk_osm)")
        border_control = [v[1] for v in sorted(border_best.values(), key=lambda v: v[1]["id"])]
        missing = [zh for pid, zh, en, tokens in BORDER_POINTS if pid not in border_best]
        if border_best:
            print(f"    {len(border_control)} border control points: "
                  + "、".join(b["name"] for b in border_control))
        if missing:
            print(f"    ! border control points not found in OSM snapshot: {'、'.join(missing)}")

        n_ways = 0
        for e in ways_d.get("elements", []):
            t = e.get("tags") or {}
            geom = (e.get("geometry") or {}).get("coordinates") or []
            if len(geom) < 2:
                continue
            n_ways += 1
            coords = [(float(x), float(y)) for x, y, *_ in geom]
            name, name_en = t.get("name"), t.get("name:en")
            rw = t.get("railway")
            if rw in ("rail", "subway", "light_rail", "tram"):
                usage = t.get("usage")
                dis = (t.get("disused") or t.get("abandoned") or "").lower() in ("yes", "alternate", "temporary")
                if usage in RAIL_BAD_USAGE or dis:
                    continue
                tier = 0 if rw in ("rail", "subway") else (1 if rw == "light_rail" else 2)
                for run in clip_line(coords):
                    rail[tier].append({"name": name, "name_en": name_en, "line": run})
                continue
            hw = t.get("highway")
            if hw in ROAD_CLASSES_QUERY:
                for run in clip_line(coords):
                    roads[hw].append({"ref": t.get("ref"), "name": name, "name_en": name_en, "line": run})
                continue
            if t.get("waterway") == "river":
                if not (name or name_en):
                    continue
                name, name_en = _fix_bad_names(name, name_en)
                for run in clip_line(coords):
                    rivers.append({"name": name, "name_en": name_en, "line": run})
                continue
            nat = t.get("natural")
            if nat == "water":
                water = (t.get("water") or "").lower()
                if water in ("pond", "basin", "wastewater", "raw", "sludge", "drain", "ditch",
                             "reflecting_pool", "pool", "canal", "lock", "river", "stream"):
                    continue
                if not (water in ("reservoir", "lake") or name or name_en):
                    continue
                rings = [[(round(x, DIGITS), round(y, DIGITS)) for x, y, *_ in coords]]
                if coords[0] != coords[-1]:
                    rings[0].append(rings[0][0])
                cx, cy = _centroid(rings)
                if not inside(cx, cy):
                    continue
                area = _ring_area_km2(rings[0], cy)
                if area < LAKE_MIN_KM2:
                    continue
                name, name_en = _fix_bad_names(name, name_en)
                lakes.append({"name": name, "name_en": name_en, "area_km2": round(area, 2), "rings": rings})
                continue
            if t.get("aeroway") == "runway":
                for run in clip_line(coords):
                    runways.append({"ref": t.get("ref"), "name": name, "line": run})
                continue
            if t.get("landuse") == "port":
                rings = [[(round(x, DIGITS), round(y, DIGITS)) for x, y, *_ in coords]]
                if coords[0] != coords[-1]:
                    rings[0].append(rings[0][0])
                cx, cy = _centroid(rings)
                if inside(cx, cy):
                    ports.append({"name": name, "name_en": name_en,
                                  "area_km2": round(_ring_area_km2(rings[0], cy), 3), "rings": rings})
                continue

        # --- dedupe parallel lines per class (attribute-preserving) ------------------------------
        stats: dict = {}
        tier_names = {0: "heavy_rail", 1: "light_rail", 2: "tram"}

        def simplify(items: list, tag: str) -> list:
            """Douglas–Peucker in map km; parallel duplicates are left to the builder's hex-link dedupe."""
            out = []
            for it in items:
                ll = [eq.inverse(x, y) for x, y in _dp([eq(x, y) for x, y in it["line"]], TOLERANCE_KM)]
                out.append({**it, "line": [[round(x, DIGITS), round(y, DIGITS)] for x, y in ll]})
            stats[tag] = {"lines": len(out),
                          "km": round(sum(_length_km([eq(x, y) for x, y in r["line"]]) for r in out))}
            return out

        rail_out = {tier: simplify(items, tier_names[tier]) for tier, items in rail.items()}
        roads_out = {hw: simplify(items, hw) for hw, items in roads.items()}

        # rivers: simplify only (they are mostly single, non-parallel lines), at the km tolerance
        rivers = [{**it, "line": [[round(x, DIGITS), round(y, DIGITS)] for x, y in
                                   _dp_km(eq, it["line"], TOLERANCE_KM)]} for it in rivers if len(it["line"]) >= 2]

        # --- parks: assemble relation geometry, keep those centred in HK -------------------------
        parks = []
        park_best: dict = {}  # relation id -> element with the most members (chunks overlap)
        for e in parks_d.get("elements", []):
            if e.get("type") != "relation":
                continue
            # The quadrant queries overlap: a park straddling a quadrant border is returned by
            # every quadrant that touches it, with the same (unclipped) member geometry. Keep one
            # copy per relation id — the one with the most members, in case a chunk is partial.
            rid = e.get("id")
            prev = park_best.get(rid)
            if prev is not None and len(prev.get("members") or []) >= len(e.get("members") or []):
                continue
            park_best[rid] = e
        for e in park_best.values():
            t = e.get("tags") or {}
            members = e.get("members") or []
            outers = _assemble_rings(members, "outer")
            inners = _assemble_rings(members, "inner")
            if not outers:
                continue
            cx, cy = _centroid(outers)
            if not inside(cx, cy):
                continue
            rings = outers + inners
            area = (sum(_ring_area_km2(r, cy) for r in outers)
                    - sum(_ring_area_km2(r, cy) for r in inners))
            name = t.get("name") or ""
            parks.append({
                "name": name or None,
                "name_en": t.get("name:en") or None,
                "name_zh": t.get("name:zh") or None,
                "operator": t.get("operator") or t.get("operator:en") or None,
                "wikidata": (t.get("wikidata") or "").strip() or None,
                "protect_class": t.get("protect_class") or None,
                "area_km2": round(max(area, 0.0), 2),
                "rings": [[[round(x, DIGITS), round(y, DIGITS)] for x, y in r] for r in rings],
                "centroid": [round(cx, DIGITS), round(cy, DIGITS)],
            })
        parks.sort(key=lambda p: -(p["area_km2"] or 0))

        # --- relations: large reservoirs/lakes and port areas as multipolygons ----------------------
        # (the per-quadrant way queries only see simple ways; HK's big reservoirs and the Kwai Tsing
        # container terminals are mapped as relations). One whole-frame query, so no dedupe needed.
        for e in rels_d.get("elements", []):
            if e.get("type") != "relation":
                continue
            t = e.get("tags") or {}
            members = e.get("members") or []
            outers = _assemble_rings(members, "outer")
            inners = _assemble_rings(members, "inner")
            if not outers:
                continue
            cx, cy = _centroid(outers)
            if not inside(cx, cy):
                continue
            rings = outers + inners
            area = (sum(_ring_area_km2(r, cy) for r in outers)
                    - sum(_ring_area_km2(r, cy) for r in inners))
            name, name_en = t.get("name"), t.get("name:en")
            if (t.get("natural") == "water" and (t.get("water") or "").lower() in ("reservoir", "lake")
                    and area >= LAKE_MIN_KM2):
                name, name_en = _fix_bad_names(name, name_en)
                lakes.append({"name": name, "name_en": name_en, "area_km2": round(area, 2),
                              "rings": [[[round(x, DIGITS), round(y, DIGITS)] for x, y in r] for r in rings]})
            elif t.get("landuse") == "port":
                ports.append({"name": name, "name_en": name_en,
                              "area_km2": round(max(area, 0.0), 3),
                              "rings": [[[round(x, DIGITS), round(y, DIGITS)] for x, y in r] for r in rings]})

        print(f"    {n_ways} ways, {len(park_best)} park relations, {len(rel_elements)} relation elements, "
              f"osm_base {osm_base}")
        print("    rail: " + ", ".join(f"{tier_names[t]} {stats.get(tier_names[t], {}).get('lines', 0)}"
                                        for t in sorted(rail_out)))
        print("    roads: " + ", ".join(f"{hw} {stats.get(hw, {}).get('lines', 0)}" for hw in sorted(roads_out)))
        print(f"    rivers {len(rivers)}, lakes {len(lakes)}, runways {len(runways)}, "
              f"ports {len(ports)}, parks {len(parks)}, stations {len(stations)}, "
              f"ferries {len(ferries)}, border {len(border_control)}")
        return {
            "vintage": f"OpenStreetMap contributors, Overpass extract {(osm_base or '?')[:7]}",
            "_files": [HAD_FILE] + [f"overpass/{p.name}" for p in sorted((self.raw_dir / "overpass").glob("*.json"))],
            "osm_base": osm_base,
            "tolerance_km": TOLERANCE_KM,
            "stations": stations,
            "rail": [{"tier": t, "name": it["name"], "name_en": it.get("name_en"), "line": it["line"]}
                     for t in sorted(rail_out) for it in rail_out[t]],
            "roads": [{"class": hw, "ref": it.get("ref"), "name": it.get("name"), "line": it["line"]}
                      for hw in sorted(roads_out) for it in roads_out[hw]],
            "rivers": rivers,
            "lakes": lakes,
            "runways": runways,
            "ports": ports,
            "parks": parks,
            "ferries": ferries,
            "border_control": border_control,
            "stats": stats,
        }
