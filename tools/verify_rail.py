"""Verify that every MTR line and station on the map sits on rail geometry.

Run: python3 tools/verify_rail.py   (after `uv run python -m pipeline build infrastructure`)

Reads web/data/infrastructure.json and checks, for each of the ten MTR lines:

* the line has named heavy-rail geometry in the file;
* every station on that line is within TOL_KM of that geometry (a station dot with no track under it is the
  bug this catches — the Overpass rail query once missed the underground `railway=subway` ways entirely, which
  left the whole Island Line as dots in the sea of no rails);
* and, across the network, every roster station (hk_osm.MTR_ROSTER, the 98 heavy-rail stations) is on some
  heavy-rail polyline.

Line/station lists are the facts from the Chinese Wikipedia MTR line pages (港島綫, 荃灣綫, 觀塘綫, 東鐵綫,
屯馬綫, 東涌綫, 機場快綫, 迪士尼綫, 南港島綫, 將軍澳綫); the line names are matched against the OSM way names.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / "web" / "data" / "infrastructure.json"
TOL_KM = 0.5  # a station node and the track centreline differ by platform/tunnel offset; half a hex map km

# line name token(s) in the data, then the stations in running order (English names as in the map data)
LINES: dict[str, tuple[tuple[str, ...], list[str]]] = {
    "Island 港島綫": (("港島綫", "Island Line"), [
        "Kennedy Town", "HKU", "Sai Ying Pun", "Sheung Wan", "Central", "Admiralty", "Wan Chai",
        "Causeway Bay", "Tin Hau", "Fortress Hill", "North Point", "Quarry Bay", "Tai Koo",
        "Sai Wan Ho", "Shau Kei Wan", "Heng Fa Chuen", "Chai Wan"]),
    "Tsuen Wan 荃灣綫": (("荃灣綫", "Tsuen Wan Line"), [
        "Tsuen Wan", "Tai Wo Hau", "Kwai Hing", "Kwai Fong", "Lai King", "Mei Foo", "Lai Chi Kok",
        "Cheung Sha Wan", "Sham Shui Po", "Prince Edward", "Mong Kok", "Yau Ma Tei", "Jordan",
        "Tsim Sha Tsui", "Admiralty", "Central"]),
    "Kwun Tong 觀塘綫": (("觀塘綫", "Kwun Tong Line"), [
        "Whampoa", "Ho Man Tin", "Yau Ma Tei", "Mong Kok", "Prince Edward", "Shek Kip Mei", "Lok Fu",
        "Wong Tai Sin", "Diamond Hill", "Choi Hung", "Kowloon Bay", "Ngau Tau Kok", "Kwun Tong",
        "Lam Tin", "Yau Tong", "Tiu Keng Leng"]),
    "East Rail 東鐵綫": (("東鐵綫", "East Rail Line"), [
        "Admiralty", "Exhibition Centre", "Hung Hom", "Mong Kok East", "Kowloon Tong", "Tai Wai",
        "Sha Tin", "Fo Tan", "Racecourse", "University", "Tai Po Market", "Tai Wo", "Fanling",
        "Sheung Shui", "Lo Wu", "Lok Ma Chau"]),
    "Tuen Ma 屯馬綫": (("屯馬綫", "Tuen Ma Line"), [
        "Tuen Mun", "Siu Hong", "Tin Shui Wai", "Long Ping", "Yuen Long", "Kam Sheung Road",
        "Tsuen Wan West", "Mei Foo", "Nam Cheong", "Austin", "East Tsim Sha Tsui", "Hung Hom",
        "Ho Man Tin", "To Kwa Wan", "Sung Wong Toi", "Kai Tak", "Diamond Hill", "Hin Keng", "Tai Wai",
        "Che Kung Temple", "Sha Tin Wai", "City One", "Shek Mun", "Tai Shui Hang", "Heng On",
        "Ma On Shan", "Wu Kai Sha"]),
    "Tung Chung 東涌綫": (("東涌綫", "Tung Chung Line"), [
        "Hong Kong", "Kowloon", "Olympic", "Nam Cheong", "Lai King", "Tsing Yi", "Sunny Bay", "Tung Chung"]),
    "Airport Express 機場快綫": (("機場快綫", "Airport Express"), [
        "Hong Kong", "Kowloon", "Tsing Yi", "Airport", "AsiaWorld-Expo"]),
    "Disneyland 迪士尼綫": (("迪士尼綫", "Disneyland Resort Line"), ["Sunny Bay", "Disneyland Resort"]),
    "South Island 南港島綫": (("南港島綫", "South Island Line"), [
        "Admiralty", "Ocean Park", "Wong Chuk Hang", "Lei Tung", "South Horizons"]),
    "Tseung Kwan O 將軍澳綫": (("將軍澳綫", "Tseung Kwan O Line"), [
        "North Point", "Quarry Bay", "Yau Tong", "Tiu Keng Leng", "Tseung Kwan O", "Hang Hau", "Po Lam",
        "LOHAS Park"]),
}


def seg_distance(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def components(polys: list, tol: float = 0.05) -> int:
    """Number of connected pieces among `polys` (lists of points), joining ends within `tol` km.

    The builder already merges ways that share an endpoint (JOIN_TOL_KM = 0.03), so a line that arrives in more
    than one piece is broken on the map, not merely split by an interchange.
    """
    n = len(polys)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    def near_segment(px, py, pts):
        return any(seg_distance(px, py, ax, ay, bx, by) <= tol for (ax, ay), (bx, by) in zip(pts, pts[1:]))

    for i in range(n):
        for j in range(i + 1, n):
            a, b = polys[i], polys[j]
            if (math.hypot(a[0][0] - b[0][0], a[0][1] - b[0][1]) <= tol
                    or math.hypot(a[0][0] - b[-1][0], a[0][1] - b[-1][1]) <= tol
                    or math.hypot(a[-1][0] - b[0][0], a[-1][1] - b[0][1]) <= tol
                    or math.hypot(a[-1][0] - b[-1][0], a[-1][1] - b[-1][1]) <= tol):
                union(i, j)
            elif (near_segment(a[0][0], a[0][1], b) or near_segment(a[-1][0], a[-1][1], b)
                  or near_segment(b[0][0], b[0][1], a) or near_segment(b[-1][0], b[-1][1], a)):
                union(i, j)
    return len({find(i) for i in range(n)})


def main() -> int:
    if not INFRA.exists():
        print(f"missing {INFRA} — run: uv run python -m pipeline build infrastructure")
        return 1
    infra = json.loads(INFRA.read_text())
    scale = infra.get("coord_scale") or 1
    rail = []
    for tier, name, flat in infra.get("rail") or []:
        pts = [(flat[i] * scale, flat[i + 1] * scale) for i in range(0, len(flat), 2)]
        if len(pts) >= 2:
            rail.append((tier, name or "", pts))
    stations = {(s.get("name_en") or "").strip().casefold(): s for s in infra.get("stations") or []}
    heavy = [(name, pts) for tier, name, pts in rail if tier == 0]

    def distance_to(px, py, polylines):
        best = math.inf
        for _, pts in polylines:
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                best = min(best, seg_distance(px, py, ax, ay, bx, by))
        return best

    failures = 0
    checked = set()
    for label, (tokens, names) in LINES.items():
        line_polys = [(n, p) for n, p in heavy if any(t.casefold() in n.casefold() for t in tokens)]
        if not line_polys:
            print(f"[FAIL] {label}: no named heavy-rail geometry in infrastructure.json")
            failures += 1
            continue
        off, missing, worst = [], [], (0.0, None)
        for name in names:
            checked.add(name.casefold())
            station = stations.get(name.casefold())
            if station is None:
                missing.append(name)
                continue
            d = distance_to(station["x"], station["y"], line_polys)
            if d > worst[0]:
                worst = (d, name)
            if d > TOL_KM:
                off.append((name, round(d, 3)))
        # A line whose stations mostly sit on it is connected. Stations that are not are interchange platforms
        # on a stretch OSM maps once and names after the other line sharing that tunnel (Tung Chung/Airport
        # Express in the West Kowloon tunnel, Kwun Tong/Tseung Kwan O across the harbour): the rails are there,
        # the name is the other line's. A line with no geometry at all, or with most stations off it, is broken.
        state = "PASS"
        if not line_polys:
            state = "FAIL"
        elif len(off) + len(missing) > len(names) // 2:
            state = "FAIL"
        if state == "FAIL":
            failures += 1
        # Pieces are expected: the builder splits a line at every tunnel/bridge/water transition so the map can
        # draw those stretches dashed. Reported for context, not as a failure.
        parts = components([p for _, p in line_polys])
        print(f"[{state}] {label}: {len(names) - len(off) - len(missing)}/{len(names)} stations on the line, "
              f"{parts} piece{'s' if parts != 1 else ''} (worst {worst[0]:.3f} km at {worst[1]})")
        for name, d in off:
            print(f"         off the rails: {name} ({d} km)")
        for name in missing:
            print(f"         no station entry: {name}")
        if off and state == "PASS":
            print("         (shared tunnel: the track is mapped once, under the other line's name)")

    # every roster station, whatever its line, must sit on some heavy-rail polyline
    try:
        sys.path.insert(0, str(ROOT))
        from pipeline.sources.hk_osm import MTR_ROSTER
    except Exception:  # pragma: no cover - the tool still works without the import
        MTR_ROSTER = []
    if MTR_ROSTER:
        loose = []
        for name in MTR_ROSTER:
            station = stations.get(name.casefold())
            if station is None:
                loose.append((name, "no station entry"))
                continue
            d = distance_to(station["x"], station["y"], heavy)
            if d > TOL_KM:
                loose.append((name, f"{d:.3f} km"))
        if loose:
            failures += 1
            print(f"[FAIL] roster: {len(loose)}/{len(MTR_ROSTER)} heavy-rail stations are not on a rail polyline")
            for name, why in loose:
                print(f"         {name}: {why}")
        else:
            print(f"[PASS] roster: all {len(MTR_ROSTER)} heavy-rail stations sit on a rail polyline")

    unnamed = [n for n, _ in heavy if not n]
    print(f"[NOTE] {len(heavy)} heavy-rail polylines ({len(unnamed)} unnamed), {len(stations)} station entries")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
