"""奇觀 (wonders): sites picked by published lists, never by taste (docs/HK_PLAN.md §5.7).

Two source families, both open:

* **hk_osm** — every OSM relation with `boundary=national_park` whose centroid lies in Hong Kong: the country
  parks, special areas, marine parks and the marine reserve, the Hong Kong UNESCO Global Geopark, the
  restricted areas (Mai Po Marshes, Sham Wan) and the nature/ecological parks. OSM carries the AFCD / Country
  and Marine Parks Authority operator metadata and Wikidata ids for these. The rule a park falls under is
  decided by its name (郊野公園/Country Park, 特別地區/Special Area, 海岸公園/Marine Park, 地質公園/Geopark,
  限制地區/Restricted Area, 自然生態公園/Nature Park, 具特殊科學價值地點/SSSI); the area is computed from the
  assembled OSM rings, the districts from the hex cells the park covers.
* **hk_ugc** — the University Grants Committee's list of UGC-funded institutions (official CSV with
  coordinates): the eight universities.

HK has no World Heritage sites and no national parks in the China sense; the country-park system (about 40%
of the territory's land area) is its equivalent flagship designation, and the Almanac says so.
"""

from __future__ import annotations

import json
import math
import re
from collections import deque
from pathlib import Path

from ..core import hk
from ..core.geo import MapProjection, Shape
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from .locate import Locator

REQUIRES = ["_world", "hk_osm", "hk_ugc", "cities.json"]
PRODUCES = ["wonders.json"]

VERSION = 1

# rule id → (kind, name pattern on the OSM name/name_en, Traditional-Chinese rule text)
RULES = [
    {"id": "country_park", "kind": "natural", "zh": "郊野公園", "en": "Country Park",
     "text": "全部郊野公園（OSM boundary=national_park，名稱含「郊野公園／Country Park」；《郊野公園條例》公告，"
             "漁農自然護理署管理）。面積由 OSM 邊界 Rings 計算。"},
    {"id": "special_area", "kind": "natural", "zh": "特別地區", "en": "Special Area",
     "text": "全部特別地區（OSM boundary=national_park，名稱含「特別地區／Special Area」）。"},
    {"id": "marine_park", "kind": "natural", "zh": "海岸公園／海岸保護區", "en": "Marine Park",
     "text": "全部海岸公園與海岸保護區（OSM boundary=national_park，名稱含「海岸公園／海岸保護區／Marine Park／Marine Reserve」）。"},
    {"id": "geopark", "kind": "natural", "zh": "世界地質公園", "en": "Geopark",
     "text": " Hong Kong UNESCO Global Geopark 的範圍（OSM boundary=national_park，名稱含「地質公園／Geopark」）。"},
    {"id": "restricted_area", "kind": "natural", "zh": "限制地區", "en": "Restricted Area",
     "text": "限制地區／禁區（OSM boundary=national_park，名稱含「限制地區／Restricted Area」，如米埔沼澤限制地區、深灣）。"},
    {"id": "nature_park", "kind": "natural", "zh": "自然生態公園", "en": "Nature Park",
     "text": "自然生態公園（OSM boundary=national_park，名稱含「自然生態公園／Nature Park」，如塱原）。"},
    {"id": "sssi", "kind": "natural", "zh": "具特殊科學價值地點", "en": "SSSI",
     "text": "具特殊科學價值地點（OSM boundary=national_park，名稱含「具特殊科學價值地點／SSSI」）。"},
    {"id": "university", "kind": "university", "zh": "大學院委員會資助院校", "en": "UGC-funded institution",
     "text": "全部八所教資會資助院校（大學教育資助委員會開放數據檔案，附官方座標）。"},
]
RULE_BY_ID = {r["id"]: r for r in RULES}
# order matters: first pattern that matches wins
PATTERN_ORDER = ["country_park", "special_area", "marine_park", "geopark", "restricted_area", "nature_park", "sssi"]


def classify_park(name: str, name_en: str) -> str | None:
    s = f"{name or ''} {name_en or ''}"
    for rid in PATTERN_ORDER:
        r = RULE_BY_ID[rid]
        if (r["zh"] and r["zh"] in s) or (r["en"] and r["en"].lower() in s.lower()):
            return rid
    return None


def short_name(name_zh: str | None, name: str | None, rid: str) -> str:
    """Map label: the Chinese name without its designation suffix."""
    base = name_zh or name or ""
    base = re.sub(r"\s*[A-Za-z].*$", "", base).strip()  # drop a trailing English part
    for suf in ("郊野公園", "特別地區", "海岸保護區", "海岸公園", "世界地質公園", "地質公園", "限制地區", "自然生態公園"):
        if base.endswith(suf):
            base = base[: -len(suf)]
            break
    return base or (name or "")[:12]


def pole_cell(grid: HexGrid, cells: list[int]) -> int | None:
    """The cell of `cells` farthest from the set's border (BFS); ties → closest to the centroid."""
    if not cells:
        return None
    cellset = set(cells)
    dist = {}
    queue = deque()
    for c in cells:
        nb = grid.neighbours(c)
        # a frame-edge cell has fewer than 6 in-range neighbours: it is on the set's border even when
        # every in-range neighbour belongs to the set (cities.py / states.py seed the same way)
        if len(nb) < 6 or any(n not in cellset for n in nb):
            dist[c] = 0
            queue.append(c)
    while queue:
        c = queue.popleft()
        for n in grid.neighbours(c):
            if n in cellset and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    far = max(dist.values())
    deep = [c for c in cells if dist.get(c) == far]
    if len(deep) == 1:
        return deep[0]
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)
    return min(deep, key=lambda c: (pts[c][0] - mx) ** 2 + (pts[c][1] - my) ** 2)


def build() -> None:
    world = load_interim("_world")
    osm = load_interim("hk_osm")
    ugc = load_interim("hk_ugc")
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    codes = list(world["states"])
    loc = Locator(world)
    proj = MapProjection(**world["projection"])

    wonders, unplaced = [], []
    counts = {r["id"]: 0 for r in RULES}

    # --- parks (hk_osm boundary=national_park) ---------------------------------------------------
    parks = sorted(osm.get("parks") or [], key=lambda p: -(p.get("area_km2") or 0))
    rank_in_rule: dict[str, int] = {}
    for p in parks:
        rid = classify_park(p.get("name"), p.get("name_en"))
        if rid is None:
            unplaced.append({"rule": None, "name": p.get("name"), "reason": "OSM 名稱無法歸類（非郊野公園体系的保護地）"})
            continue
        shapes = [Shape([[proj(lon, lat) for lon, lat in ring] for ring in p["rings"]])]
        cells = loc.covered_cells(shapes)
        # include lake/water cells too (a park covers its reservoirs)
        water_cells = [i for i in range(grid.size)
                       if world["water"][i] != 0 and any(sh.contains(*grid.center(*grid.col_row(i))) for sh in shapes)]
        all_cells = sorted(set(cells) | set(water_cells))
        anchor = pole_cell(grid, all_cells) if all_cells else None
        if anchor is None:
            unplaced.append({"rule": rid, "name": p.get("name"), "reason": "無六邊形格子（邊界過小或未落在地圖框架內）"})
            continue
        x, y = grid.center(*grid.col_row(anchor))
        # A marine park poles in open water (owner −1): keep the marker there, but attribute the
        # district of the nearest land cell so state/cbsa are never null for a placed wonder.
        state_cell = anchor if owner[anchor] >= 0 else loc.land_cell(x, y, rings=16)
        districts = sorted({codes[owner[i]] for i in all_cells if owner[i] >= 0})
        rank_in_rule[rid] = rank_in_rule.get(rid, 0) + 1
        counts[rid] += 1
        r = RULE_BY_ID[rid]
        name_zh = p.get("name_zh") or (p.get("name") or "").split(" ")[0]
        desc = (f"{r['zh']}（{r['text'].split('（')[0].strip()}）。"
                f"面積約 {p.get('area_km2') or '?'} 平方公里，涵蓋 {len(districts)} 個區"
                f"（{'、'.join(districts[:6])}{'…' if len(districts) > 6 else ''}）。")
        if p.get("operator"):
            desc += f"管理：{p['operator']}。"
        if p.get("wikidata"):
            desc += f"Wikidata：{p['wikidata']}。"
        slug = re.sub(r"[^A-Za-z0-9]+", "-", (p.get("name_en") or name_zh or "park")).strip("-").lower()
        wonders.append({
            "id": f"osm-{p.get('wikidata') or slug or len(wonders)}",
            "name": p.get("name") or name_zh,
            "name_en": p.get("name_en"),
            "short": short_name(name_zh, p.get("name"), rid),
            "kind": r["kind"],
            "rule": rid,
            "rank": rank_in_rule[rid],
            "metrics": {"area_km2": p.get("area_km2"), "districts": districts,
                        "operator": p.get("operator"), "wikidata": p.get("wikidata")},
            "desc": desc,
            "x": round(x, 2), "y": round(y, 2), "cell": anchor, "cells": all_cells or None,
            "county": None, "cbsa": loc.city_of(state_cell), "state": loc.state_of(state_cell),
            "curated": False, "geo": "osm", "approx": False,
        })

    # --- universities (hk_ugc) ---------------------------------------------------------------------
    for inst in ugc.get("institutions") or []:
        x, y, cell = loc.place(inst["lon"], inst["lat"], rings=2)
        if cell < 0:
            unplaced.append({"rule": "university", "name": inst["name"], "reason": "座標附近無本港陸地格子"})
            continue
        counts["university"] += 1
        xs, ys = loc.settle(x, y, cell)
        slug = re.sub(r"[^A-Za-z0-9]+", "-", inst["name"]).strip("-").lower()
        desc = f"{inst['name']}（教資會資助院校）。"
        if inst.get("address"):
            desc += f"地址：{inst['address']}。"
        if inst.get("website"):
            desc += f"網站：{inst['website']}。"
        wonders.append({
            "id": f"ugc-{slug}",
            "name": inst["name"],
            "name_en": None,
            "short": inst["name"],
            "kind": "university",
            "rule": "university",
            "rank": counts["university"],
            "metrics": {"address": inst.get("address"), "website": inst.get("website")},
            "desc": desc,
            "x": xs, "y": ys, "cell": cell, "cells": None,
            "county": None, "cbsa": loc.city_of(cell), "state": loc.state_of(cell),
            "curated": False, "geo": "ugc", "approx": False,
        })

    write_web("wonders.json", {
        "version": VERSION,
        "vintage": {"parks": osm.get("vintage"), "universities": ugc.get("vintage")},
        "sources": ["hk_osm", "hk_ugc"],
        "rules": [{"id": r["id"], "kind": r["kind"], "kinds": [r["kind"]], "year": None, "text": r["text"]}
                  for r in RULES],
        "national": {rid: counts[rid] for rid in counts},
        "wonders": wonders,
        "unplaced": unplaced,
    })
    print(f"    wonders.json: {len(wonders)} sites "
          f"({', '.join(f'{rid} {counts[rid]}' for rid in counts if counts[rid])}), {len(unplaced)} unplaced")


def check(web_dir: Path) -> list[tuple[str, str]]:
    import json

    out: list[tuple[str, str]] = []
    p = Path(web_dir) / "wonders.json"
    if not p.exists():
        return [("NOTE", "wonders.json missing (run: uv run python -m pipeline build wonders)")]
    won = json.loads(p.read_text(encoding="utf-8"))
    items = won.get("wonders") or []
    by_rule = {}
    for w in items:
        by_rule.setdefault(w.get("rule"), []).append(w)
    if len(by_rule.get("university") or []) != 8:
        out.append(("FAIL", f"wonders.json: {len(by_rule.get('university') or [])} universities, expected 8"))
    else:
        out.append(("PASS", "wonders.json: 8 UGC-funded universities"))
    cp = by_rule.get("country_park") or []
    if len(cp) < 20:
        out.append(("WARN", f"only {len(cp)} country parks mapped (expected ~24)"))
    else:
        out.append(("PASS", f"wonders.json: {len(cp)} country parks"))
    names = {w.get("name") or "" for w in items}
    if not any("大帽山" in n or "Tai Mo Shan" in n for n in names):
        out.append(("WARN", "Tai Mo Shan country park not among the mapped parks"))
    else:
        out.append(("PASS", "Tai Mo Shan country park mapped"))
    bad_state = [w.get("id") for w in items if w.get("state") not in hk.DISTRICTS]
    if bad_state:
        out.append(("FAIL", f"wonders with a non-district state: {bad_state}"))
    return out