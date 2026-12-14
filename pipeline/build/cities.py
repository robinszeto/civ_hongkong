"""Banner cities and the nation record: the 18 District Council districts (docs/HK_PLAN.md §5.2).

Helper conventions kept from chinaciv: cities.json is a list sorted by population (stats year) descending, nulls
last; every unit carries the same economic shape; `null` never stands in for 0. Hong Kong differences:

* Rows are the 18 districts (ids are the official one-letter District Council district codes). There is no
  county tier: `counties` is [] and each site's `county` is null.
* A district is both a state and a city, so `states` is [its own code].
* Population is the C&SD land-based mid-year estimate of the stats year (table 110-02001); the census對照 is
  the 2021 Population Census (the 2026 census was still being enumerated). Growth is mid-2020 → mid-2025.
* GDP is null for every district: HK's official statistics do not publish GDP by district. The note says so;
  the yields use Business Establishments Statistics employment instead (build/yields.py).
* Banner anchor: the district's pole of inaccessibility (the land hex farthest from its borders) — HK's district
  offices are not published with coordinates in an open dataset, so the geometric anchor is used and documented.
* Extra HK fields (additive, rendered by the city panel / City View): area_km2, density, dep_ratio,
  establishments, bess_year, education (latest GHS educational attainment), income (median household
  income), age (median age + age structure), tenure (owner-occupier / tenant shares), census21 (selected
  2021 census indicators), name_en, region.
"""

from __future__ import annotations

import json
import math
from collections import Counter, deque
from pathlib import Path

from ..core import hk
from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from . import growth, yields

REQUIRES = ["_world", "hk_censd_pop", "hk_censd_econ", "hk_censd_edu", "hk_censd_income", "hk_censd_age",
            "hk_censd_tenure", "hk_census21"]
PRODUCES = ["cities.json", "nation.json"]

CURRENCY = hk.CURRENCY
SCOPE = "中華人民共和國香港特別行政區（18 個區議會分區）"
GDP_NOTE = ("政府統計處沒有發布分區 GDP（國家賬目只按全港編製），因此本區的地區生產總值為空（非 0）；"
            "經濟活動以業務機構統計的就業人數表示（見「產出」頁）。")


def pole_of_inaccessibility(grid: HexGrid, owner: list[int], s: int) -> int | None:
    """The district's land hex farthest from its borders (multi-source BFS); None if it owns no hex."""
    cells = [i for i, o in enumerate(owner) if o == s]
    if not cells:
        return None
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
    # deepest hex; ties → the one closest to the district's centroid
    far = max(dist.values())
    deep = [c for c in cells if dist[c] == far]
    if len(deep) == 1:
        return deep[0]
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)
    return min(deep, key=lambda c: (pts[c][0] - mx) ** 2 + (pts[c][1] - my) ** 2)


# Selected 2021 census indicators for the city panel (labels come from the census21 interim).
CENSUS21_KEYS = [
    "t_pop", "pop_m", "pop_f", "sr", "age_1", "age_2", "age_3", "age_4", "age_5", "t_ma",
    "edu_deg", "edu_sub", "t_lf", "lfpr_t", "t_wp", "plw_same", "nwp_re", "nwp_st",
    "t_mmearn", "mmearn_m", "mmearn_f", "t_mmearn_xfdh",
    "wp_j", "wp_k", "wp_l", "wp_m", "wp_n", "wp_o", "wp_p", "wp_q", "wp_r", "wp_s", "wp_t",
    "dh", "adhz", "ma_hh", "dh_pub", "dh_s", "dh_pri", "dm_r", "fa_m",
]


def build() -> None:
    world = load_interim("_world")
    pop = load_interim("hk_censd_pop")
    econ = load_interim("hk_censd_econ")
    edu = load_interim("hk_censd_edu")
    income = load_interim("hk_censd_income")
    age = load_interim("hk_censd_age")
    tenure = load_interim("hk_censd_tenure")
    cen = load_interim("hk_census21")
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    codes = list(world["states"])
    year = pop["year"]
    bess = econ["bess"]
    gdp = econ["gdp"]

    banner_ids = codes[:]  # every district is a banner city
    bases = yields.choose_bases(bess, banner_ids)

    rows = []
    for k, code in enumerate(codes):
        name_zh, name_en, region = hk.DISTRICTS[code]
        p = pop["districts"][code]
        b = bess["districts"][code]
        c21 = cen["districts"][code]["indicators"]
        pop_base = p.get("pop_series", {}).get(str(hk.GROWTH_WINDOW[0]))
        jobs = b.get("by_industry") or None
        cell = pole_of_inaccessibility(grid, owner, k)
        if cell is None or cell < 0:
            raise ValueError(f"cities: district {code} has no land hex")
        x, y = grid.center(*grid.col_row(cell))
        footprint = sorted(i for i, o in enumerate(owner) if o == k)
        rows.append({
            "id": code,
            "name": name_zh,
            "full": name_zh,
            "name_en": name_en,
            "region": region,
            "kind": hk.KIND,
            "kind_label": hk.KIND_LABEL,
            "states": [code],
            "metro": True,
            "capital": False,
            "province_capital": False,
            "capital_label": None,
            "x": round(x, 2),
            "y": round(y, 2),
            "cell": cell,
            "population": p.get("pop"),
            "population_year": p.get("pop_year"),
            "pop_census_2021": c21.get("t_pop"),
            "pop_series": {k: v for k, v in (p.get("pop_series") or {}).items()},
            "employed": b.get("engaged"),
            "yields": yields.yields_of(bases, jobs),
            "jobs": jobs,
            "gdp": None,
            "gdp_year": None,
            "currency": CURRENCY,
            "gdp_by_industry": None,
            "growth": growth.rate(p.get("pop"), pop_base),
            "growth_years": growth.window(year),
            "counties": [],
            "footprint": footprint,
            "note": GDP_NOTE,
            # --- HK additions -------------------------------------------------------------
            "area_km2": p.get("area_km2"),
            "density": p.get("density"),
            "dep_ratio": p.get("dep_ratio"),
            "dep_ratio_year": p.get("dep_ratio_year"),
            "establishments": b.get("establishments"),
            "bess_year": bess.get("year"),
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
            "census21": {kk: c21.get(kk) for kk in CENSUS21_KEYS},
        })
    rows.sort(key=lambda r: (-(r["population"] or 0), r["id"]))

    # ranks + peers -----------------------------------------------------------------------------
    def rank_of(getter):
        vals = [(r["id"], getter(r)) for r in rows]
        have = sorted([(v, i) for i, (_, v) in enumerate(vals) if isinstance(v, (int, float))], reverse=True)
        out = {i: None for i in range(len(rows))}
        for rank, (v, i) in enumerate(have, 1):
            out[i] = rank
        return out

    pop_rank = rank_of(lambda r: r["population"])
    growth_rank = rank_of(lambda r: r["growth"])
    yield_ranks = {key: rank_of(lambda r, key=key: r["yields"].get(key)) for key in yields.YIELD_KEYS}
    for i, r in enumerate(rows):
        r["ranks"] = {"population": pop_rank[i], "gdp": None, "gdp_per_capita": None,
                      "growth": growth_rank[i],
                      **{key: yield_ranks[key][i] for key in yields.YIELD_KEYS}}
    by_pop = sorted(rows, key=lambda r: -(r["population"] or 0))
    for r in rows:
        p0 = math.log(r["population"] or 1)
        others = [o for o in rows if o is not r]
        r["peers"] = [o["id"] for o in sorted(others, key=lambda o: abs(math.log(o["population"] or 1) - p0))[:5]]

    write_web("cities.json", rows)

    # --- nation.json ------------------------------------------------------------------------------
    tot = pop["total"]
    pop_base_tot = tot.get("pop_series", {}).get(str(hk.GROWTH_WINDOW[0]))
    tot_jobs = bess["total"].get("by_industry") or None
    gdp_mkt = gdp["market_prices_m"].get(str(year))
    act = gdp["by_activity_m"]
    nation = {
        "population": tot.get("pop"),
        "population_year": tot.get("pop_year"),
        "pop_census_2021": cen["total"]["indicators"].get("t_pop"),
        "education": {
            "year": edu["year"],
            "share": (edu["total"]["share"].get(str(edu["year"])) or {}),
            "count": (edu["total"]["count"].get(str(edu["year"])) or {}),
        },
        "income": {"year": income["year"],
                   "median": income["total"]["median_household_income"].get(str(income["year"]))},
        "age": {"year": age["year"], "median": age["total"]["median_age"].get(str(age["year"])),
                "share": (age["total"]["share"].get(str(age["year"])) or {})},
        "tenure": {"year": tenure["year"],
                   "share": (tenure["total"]["share"].get(str(tenure["year"])) or {}),
                   "count": (tenure["total"]["count"].get(str(tenure["year"])) or {})},
        "pop_series": {k: v for k, v in (tot.get("pop_series") or {}).items()},
        "employed": bess["total"].get("engaged"),
        "yields": yields.yields_of(bases, tot_jobs),
        "jobs": tot_jobs,
        "gdp": gdp_mkt * 1e6 if isinstance(gdp_mkt, (int, float)) else None,
        "gdp_year": year if gdp_mkt is not None else None,
        "gdp_series": {k: v * 1e6 for k, v in (gdp.get("market_prices_m") or {}).items()},
        "gdp_by_industry_series": {
            key: {k: v * 1e6 for k, v in (series or {}).items()}
            for key, series in (gdp.get("by_activity_series_m") or {}).items()
        },
        "currency": CURRENCY,
        "gdp_by_industry": {"primary": act["primary"] * 1e6, "secondary": act["secondary"] * 1e6,
                            "tertiary": act["tertiary"] * 1e6},
        "growth": growth.rate(tot.get("pop"), pop_base_tot),
        "growth_years": growth.window(year),
    }
    write_web("nation.json", {
        "vintage": f"中期人口估計 {year} 年；教育程度、住戶收入、年齡與居住權 {year} 年；2021 年人口普查；{year} 年本地生產總值",
        "year": year,
        "census_year": hk.CENSUS_YEAR,
        "gdp_vintage": f"政府統計處統計表 310-34102（{year} 年，按當期市場價格）；三次產業：310-34101（基本價格增加值）",
        "industry_vintage": f"政府統計處統計表 215-16002 業務機構統計（{year} 年月度年平均）",
        "currency": CURRENCY,
        "scope": SCOPE,
        "nation": nation,
        "yields": yields.yield_defs(bess, banner_ids, bases),
        "industries": bess["sections"],
        "rule": ("城市＝18 個區議會分區（官方代號 A–T）。人口＝中期人口估計（110-02001）；普查對照＝2021 年人口普查；"
                 "增長＝2020→2025 年中期估計。就業＝業務機構統計從業人數（215-16002，公務員除外，"
                 f"{year} 年月度年平均）。分區 GDP 未發布（null，非 0）；全港 GDP 見 nation.gdp。"
                 "空缺一律為 null，從不以 0 代替。"),
    })
    sizes = Counter(owner)
    print(f"    {len(rows)} district banners; nation pop {nation['population']}, gdp HK${(nation['gdp'] or 0)/1e12:.2f}T")


def check(web_dir: Path) -> list[tuple[str, str]]:
    """HK-specific checks of cities.json and nation.json."""
    out: list[tuple[str, str]] = []
    p = Path(web_dir) / "cities.json"
    if not p.exists():
        return [("NOTE", "cities.json missing (run: uv run python -m pipeline build cities)")]
    rows = json.loads(p.read_text(encoding="utf-8"))
    if len(rows) != 18:
        out.append(("FAIL", f"cities.json has {len(rows)} rows, expected 18 districts"))
    else:
        out.append(("PASS", "cities.json: 18 district banners"))
    ids = [r.get("id") for r in rows]
    if sorted(ids) != hk.codes():
        out.append(("FAIL", f"cities.json ids are not the 18 district codes: {ids}"))
    pops = [r.get("population") for r in rows]
    if pops != sorted(pops, reverse=True):
        out.append(("FAIL", "cities.json is not sorted by population descending"))
    if any(r.get("currency") != CURRENCY for r in rows):
        out.append(("FAIL", "cities.json currency must be HKD"))
    if all(r.get("gdp") is None for r in rows) and all(r.get("note") for r in rows):
        out.append(("PASS", "district GDP null everywhere with an explanatory note (no district GDP published)"))
    else:
        out.append(("WARN", "district GDP handling: expected null + note everywhere"))
    np = Path(web_dir) / "nation.json"
    if np.exists():
        nat = json.loads(np.read_text(encoding="utf-8"))
        g = nat.get("nation", {}).get("gdp")
        if not (isinstance(g, (int, float)) and 2e12 <= g <= 6e12):
            out.append(("WARN", f"nation GDP HK${g} outside the plausible 2–6 trillion window"))
        else:
            out.append(("PASS", f"nation GDP HK${g/1e12:.2f} trillion ({nat.get('year')})"))
        if nat.get("currency") != CURRENCY:
            out.append(("FAIL", "nation.json currency must be HKD"))
        natrec = nat.get("nation") or {}
        ps = natrec.get("pop_series") or {}
        gs = natrec.get("gdp_series") or {}
        if len(ps) < 20 or len(gs) < 20:
            out.append(("WARN", f"nation series short: {len(ps)} population years, {len(gs)} GDP years"))
        else:
            out.append(("PASS", f"nation series: population {min(ps)}–{max(ps)}, GDP {min(gs)}–{max(gs)}"))
        if ps and ps.get(str(nat.get("year"))) != natrec.get("population"):
            out.append(("WARN", "nation.pop_series does not agree with nation.population at the stats year"))
        if gs and gs.get(str(nat.get("year"))) != natrec.get("gdp"):
            out.append(("WARN", "nation.gdp_series does not agree with nation.gdp at the stats year"))
    return out