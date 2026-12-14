"""States: the 18 District Council districts, in world.json order (docs/HK_PLAN.md §5.4).

The file keeps its legacy name `states.json` and key names (`fips` = the district code, legacy from the
two-digit province codes of chinaciv/usaciv). Rows follow world.json `states` order (district codes A–T).

Each row carries the same economic shape as cities.json (GDP null everywhere — HK publishes no district GDP —
with the explanatory note), plus:

* `label`: {x, y, angle, size} — the suggested anchor for the big district name (pole-of-inaccessibility fit,
  clamped to HK's scale: 2–12 map km font height).
* `land`: land-cover shares as 0..1 fractions (mean of world.json `pct` over the district's sampled cells).
* `energy`: {unit: "MW", total, by_type, sites, note} summed from resources.json items whose `state` is the
  district code (only mapped power-plant sites count, not the district's whole capacity).
* `ranks`: per yield key, 1 = largest among districts with a value.
* HK additions: area_km2, density, dep_ratio (+ year), education (latest GHS attainment), income (median
  household income), age (median age + age structure), tenure (owner-occupier / tenant shares), name_en,
  region.
"""

from __future__ import annotations

import json
import math
from collections import deque
from pathlib import Path

from ..core import hk
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from . import growth, yields

REQUIRES = ["_world", "hk_censd_pop", "hk_censd_econ", "hk_censd_edu", "hk_censd_income", "hk_censd_age",
            "hk_censd_tenure", "hk_census21", "nation.json", "resources.json"]
PRODUCES = ["states.json"]

CURRENCY = hk.CURRENCY
GDP_NOTE = ("政府統計處沒有發布分區 GDP（國家賬目只按全港編製），因此本區的地區生產總值為空（非 0）；"
            "經濟活動以業務機構統計的就業人數表示（見「產出」頁）。")

MIN_LABEL_KM, MAX_LABEL_KM = 2.0, 12.0  # suggested font height range, map km (HK scale)


def text_em(name: str) -> float:
    """Approximate label width in em: ~1 em per CJK character, ~0.6 em per Latin one."""
    return sum(1.0 if ord(ch) >= 0x2E80 else 0.6 for ch in name or "")


def label_anchor(grid, owner: list[int], s: int, name: str) -> dict | None:
    """{x, y, angle, size} for district index `s`, or None if it owns no hex.

    angle: degrees, clockwise on screen (y down), in (-90, 90]. size: suggested font height in map km.
    Same algorithm as chinaciv's states.py (BFS pole of inaccessibility, principal-axis tilt, ray-cast fit),
    clamped to HK's map scale.
    """
    cells = [i for i, o in enumerate(owner) if o == s]
    if not cells:
        return None
    em = max(text_em(name), 2.4)
    dist = {}
    queue = deque()
    for c in cells:
        nb = grid.neighbours(c)
        if len(nb) < 6 or any(owner[n] != s for n in nb):
            dist[c] = 0
            queue.append(c)
    while queue:
        c = queue.popleft()
        for n in grid.neighbours(c):
            if owner[n] == s and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)

    sxx = sum((p[0] - mx) ** 2 for p in pts.values())
    syy = sum((p[1] - my) ** 2 for p in pts.values())
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts.values())
    theta = 0.5 * math.atan2(2 * sxy, sxx - syy)
    angles = [0.0] + ([theta] if 1 <= abs(math.degrees(theta)) <= 45 else [])
    step = grid.radius / 4

    def reach(x: float, y: float, ux: float, uy: float) -> float:
        t = 0.0
        while True:
            c = grid.cell_at(x + (t + step) * ux, y + (t + step) * uy)
            if c < 0 or owner[c] != s:
                return t + step / 2
            t += step

    def fit(c: int, t: float) -> float:
        (x, y), ux, uy = pts[c], math.cos(t), math.sin(t)
        across = 2 * min(reach(x, y, -uy, ux), reach(x, y, uy, -ux))
        h, offsets = 0.8 * across, [0.0]
        for _ in range(3):
            along = min(
                2 * min(reach(x - o * uy, y + o * ux, ux, uy), reach(x - o * uy, y + o * ux, -ux, -uy))
                for o in offsets
            )
            h = min(h, 0.9 * along / em)
            offsets = [0.0, h / 2, -h / 2]
        return h

    far = max(dist.values())
    best = None
    for c in cells:
        if dist[c] < far - 1:
            continue
        for t in angles:
            size = fit(c, t) / (1.25 if t else 1.0)
            score = (round(size, 1), -math.hypot(pts[c][0] - mx, pts[c][1] - my))
            if best is None or score > best[0]:
                best = (score, c, t, size * (1.25 if t else 1.0))
    _, pole, angle, size = best
    px, py = pts[pole]
    return {
        "x": round(px, 2),
        "y": round(py, 2),
        "angle": round(math.degrees(angle), 1),
        "size": round(max(MIN_LABEL_KM, min(MAX_LABEL_KM, size)), 1),
    }


PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]
ENERGY_NOTE = "只統計作為資源標在地圖上的電廠（GEM 追蹤的運行中機組），並非該區的全部裝機容量。"


def land_shares(world: dict, s: int) -> dict | None:
    """Mean world `pct` (0..100) over the district's cells with land-cover samples, as 0..1 fractions."""
    pct, cover, owner = world.get("pct"), world.get("cover"), world["owner"]
    if not pct or not cover:
        return None
    cells = [i for i, o in enumerate(owner) if o == s and cover[i]]
    if not cells:
        return None
    return {k: round(sum(pct[k][i] for i in cells) / len(cells) / 100, 3) for k in PCT_KEYS}


def energy_by_state(web_dir: Path = WEB_DATA) -> dict[str, dict] | None:
    """district code → {unit, total, by_type, sites, note} summed from resources.json items of every MW type;
    None if resources.json is not built."""
    path = Path(web_dir) / "resources.json"
    if not path.exists():
        return None
    res = json.loads(path.read_text(encoding="utf-8"))
    items = res.get("items") or []
    if any(it.get("state") and str(it["state"]) not in hk.DISTRICTS for it in items):
        print("    resources.json is not keyed by district code: energy left null")
        return None
    mw_types = [t["id"] for t in res.get("types", []) if t.get("unit") == "MW"]
    mw: dict[str, dict] = {}
    sites: dict[str, dict] = {}
    for it in items:
        if it["type"] in mw_types and it.get("state"):
            mw.setdefault(it["state"], dict.fromkeys(mw_types, 0))[it["type"]] += it["value"] or 0
            sites.setdefault(it["state"], dict.fromkeys(mw_types, 0))[it["type"]] += 1
    out = {}
    for code in ["", *mw]:
        by_type = {k: round(v) for k, v in mw.get(code, dict.fromkeys(mw_types, 0)).items()}
        out[code] = {"unit": "MW", "total": sum(by_type.values()), "by_type": by_type,
                     "sites": sites.get(code, dict.fromkeys(mw_types, 0)), "note": ENERGY_NOTE}
    return out


def build() -> None:
    world = load_interim("_world")
    pop = load_interim("hk_censd_pop")
    econ = load_interim("hk_censd_econ")
    edu = load_interim("hk_censd_edu")
    income = load_interim("hk_censd_income")
    age = load_interim("hk_censd_age")
    tenure = load_interim("hk_censd_tenure")
    cen = load_interim("hk_census21")
    grid_json = world["grid"]
    from ..core.hexgrid import HexGrid
    grid = HexGrid(**grid_json)
    owner = world["owner"]
    codes = list(world["states"])
    year = pop["year"]
    bess = econ["bess"]

    bases = yields.choose_bases(bess, codes)
    energy = energy_by_state()

    rows = []
    for k, code in enumerate(codes):
        name_zh, name_en, region = hk.DISTRICTS[code]
        p = pop["districts"][code]
        b = bess["districts"][code]
        c21 = cen["districts"][code]["indicators"]
        pop_base = p.get("pop_series", {}).get(str(hk.GROWTH_WINDOW[0]))
        jobs = b.get("by_industry") or None
        rows.append({
            "fips": code,
            "abbr": name_zh,
            "name": name_zh,
            "full": name_zh,
            "name_en": name_en,
            "region": region,
            "kind": hk.KIND,
            "kind_label": hk.KIND_LABEL,
            "population": p.get("pop"),
            "population_year": p.get("pop_year"),
            "pop_census_2021": c21.get("t_pop"),
            "employed": b.get("engaged"),
            "yields": yields.yields_of(bases, jobs),
            "jobs": jobs,
            "gdp": None,
            "gdp_year": None,
            "currency": CURRENCY,
            "gdp_by_industry": None,
            "growth": growth.rate(p.get("pop"), pop_base),
            "growth_years": growth.window(year),
            "ranks": {},
            "label": label_anchor(grid, owner, k, name_zh),
            "land": land_shares(world, k),
            "energy": (energy or {}).get(code),
            "note": GDP_NOTE,
            # --- HK additions -------------------------------------------------------------
            "area_km2": p.get("area_km2"),
            "density": p.get("density"),
            "dep_ratio": p.get("dep_ratio"),
            "dep_ratio_year": p.get("dep_ratio_year"),
            "education": {
                "year": edu["year"],
                "share": (edu["districts"][code]["share"].get(str(edu["year"])) or {}),
                "count": (edu["districts"][code]["count"].get(str(edu["year"])) or {}),
            },
            "income": {
                "year": income["year"],
                "median": income["districts"][code]["median_household_income"].get(str(income["year"])),
            },
            "age": {
                "year": age["year"],
                "median": age["districts"][code]["median_age"].get(str(age["year"])),
                "share": (age["districts"][code]["share"].get(str(age["year"])) or {}),
            },
            "tenure": {
                "year": tenure["year"],
                "share": (tenure["districts"][code]["share"].get(str(tenure["year"])) or {}),
                "count": (tenure["districts"][code]["count"].get(str(tenure["year"])) or {}),
            },
        })

    # ranks per yield among districts with a value
    def rank_of(getter):
        have = sorted([(getter(r), i) for i, r in enumerate(rows) if isinstance(getter(r), (int, float))],
                      reverse=True)
        out = [None] * len(rows)
        for rank, (v, i) in enumerate(have, 1):
            out[i] = rank
        return out

    for key in yields.YIELD_KEYS:
        rk = rank_of(lambda r, key=key: r["yields"].get(key))
        for i, r in enumerate(rows):
            r["ranks"][key] = rk[i]

    write_web("states.json", rows)
    print(f"    states.json: {len(rows)} districts in world order")


def check(web_dir: Path) -> list[tuple[str, str]]:
    """HK-specific checks of states.json."""
    out: list[tuple[str, str]] = []
    p = Path(web_dir) / "states.json"
    if not p.exists():
        return [("NOTE", "states.json missing (run: uv run python -m pipeline build states)")]
    rows = json.loads(p.read_text(encoding="utf-8"))
    w = json.loads((Path(web_dir) / "world.json").read_text(encoding="utf-8")) if (Path(web_dir) / "world.json").exists() else {}
    codes = [s.get("fips") for s in w.get("states", [])]
    if codes and [r.get("fips") for r in rows] != codes:
        out.append(("FAIL", "states.json order/disagrees with world.json states"))
    elif len(rows) != 18:
        out.append(("FAIL", f"states.json has {len(rows)} rows, expected 18"))
    else:
        out.append(("PASS", "states.json: 18 districts in world order"))
    bad = [r.get("fips") for r in rows if r.get("currency") != CURRENCY]
    if bad:
        out.append(("FAIL", f"states.json currency must be HKD: {bad}"))
    nolabel = [r.get("fips") for r in rows if not r.get("label")]
    if nolabel:
        out.append(("WARN", f"districts without a label anchor: {nolabel}"))
    return out