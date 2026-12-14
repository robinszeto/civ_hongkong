"""District lenses (docs/DATA_CONTRACTS.md): population density, employment density and degree share.

The frontend lens machinery (web/js/ui/lenses.js, world.js applyLens) was inherited from usaciv/chinaciv
and left dormant in phase 1. This builder turns the district figures already computed for cities.json into
per-hex values: every land hex of a district carries the district's value; water and the mainland stay
null (the map greys them, never 0).

Lenses built here:

* 人口密度 — mid-year population estimate ÷ district area (C&SD 110-02001), 2025, log colour scale.
* 就業密度 — persons engaged (Business Establishments Statistics, C&SD 215-16002) ÷ district area, 2025, log.
* 學位人口比例 — share of the population aged 15+ whose highest attainment is a degree (GHS, C&SD
  110-06812), 2025, linear colour scale. District shares span roughly 18% (Kwai Tsing) to 50% (Central and
  Western), so a linear ramp reads the gap directly.
* 住戶收入中位數 — median monthly household income (GHS, C&SD 130-06806), 2025, linear (HK$24,900 in Kwun
  Tong to HK$45,000 in Central and Western).
* 年齡中位數 — median age of the land-based non-institutional population (GHS, C&SD 110-06831), 2025,
  linear (42 years in Islands to 51 in Wong Tai Sin).

The two density lenses use a log scale because Hong Kong's district densities span two orders of magnitude
(Islands ~1,100 people/km², Kwun Tong ~59,000). The percentage, income and age lenses stay linear.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "cities.json", "hk_censd_pop", "hk_censd_econ", "hk_censd_edu", "hk_censd_income",
            "hk_censd_age"]
PRODUCES = ["lenses.json"]

# Warm ramp shared by the two density lenses (light → dark red), readable on the parchment map.
RAMP = ["#f5eed9", "#efd79a", "#e0a75e", "#ca6f45", "#9c4033", "#5a2024"]
# Cool ramp for education (fractions of the population), so it does not read as another density layer.
EDU_RAMP = ["#eef3f5", "#c9dde6", "#8fbccc", "#5596b3", "#2d6f95", "#123f63"]
# Gold ramp for money and violet for age, keeping the five lenses visually distinct.
INCOME_RAMP = ["#f7f1dc", "#ecdcae", "#dcc078", "#c79a4a", "#a9742d", "#7a4a1b"]
AGE_RAMP = ["#f1eef5", "#d9d1e3", "#b9aacb", "#957fb0", "#705992", "#4a3566"]


def _nice_bounds(values: list[float]) -> list[int]:
    """Log-scale display domain: 1/2/5 × 10^k below the minimum and above the maximum."""
    lo = min(values)
    hi = max(values)

    def floor_nice(v: float) -> int:
        e = math.floor(math.log10(v))
        f = v / 10 ** e
        m = 1 if f < 2 else 2 if f < 5 else 5
        return int(m * 10 ** e)

    def ceil_nice(v: float) -> int:
        e = math.floor(math.log10(v))
        f = v / 10 ** e
        m = 1 if f <= 1 else 2 if f <= 2 else 5 if f <= 5 else 10
        return int(m * 10 ** e)

    lo, hi = floor_nice(lo), ceil_nice(hi)
    return [lo, max(hi, lo * 10)]


def _pct_bounds(values: list[float]) -> list[float]:
    """Linear display domain for shares (0..1): rounded outward to 5 percentage points."""
    step = 0.05
    lo = math.floor(min(values) / step) * step
    hi = math.ceil(max(values) / step) * step
    if hi <= lo:
        hi = lo + step
    return [round(lo, 2), round(hi, 2)]


def _linear_bounds(values: list[float], step: float) -> list[float]:
    """Linear display domain rounded outward to a round step (income HK$5,000; age 2 years)."""
    lo = math.floor(min(values) / step) * step
    hi = math.ceil(max(values) / step) * step
    if hi <= lo:
        hi = lo + step
    return [round(lo), round(hi)]


def _per_cell(world: dict, by_code: dict[str, float | None]) -> list:
    owner = world["owner"]
    codes = list(world["states"])
    return [by_code.get(codes[o]) if o >= 0 else None for o in owner]


def _density(row: dict, numerator: str) -> float | None:
    area = row.get("area_km2")
    n = row.get(numerator)
    if not isinstance(area, (int, float)) or area <= 0 or not isinstance(n, (int, float)) or n <= 0:
        return None
    return n / area


def build() -> None:
    world = load_interim("_world")
    cities_path = WEB_DATA / "cities.json"
    if not cities_path.exists():
        raise FileNotFoundError("cities.json missing – run: uv run python -m pipeline build cities")
    rows = json.loads(cities_path.read_text(encoding="utf-8"))
    by_id = {r["id"]: r for r in rows}
    codes = list(world["states"])
    missing = [c for c in codes if c not in by_id]
    if missing:
        raise ValueError(f"lenses: cities.json is missing districts {missing}")

    pop_density = {c: _density(by_id[c], "population") for c in codes}
    emp_density = {c: _density(by_id[c], "employed") for c in codes}
    edu_degree = {}
    for c in codes:
        share = ((by_id[c].get("education") or {}).get("share") or {}).get("post_secondary_degree")
        edu_degree[c] = share / 100 if isinstance(share, (int, float)) else None
    income_median = {c: (by_id[c].get("income") or {}).get("median") for c in codes}
    age_median = {c: (by_id[c].get("age") or {}).get("median") for c in codes}

    lenses = []
    for lid, name, group, emoji, unit, fmt, scale, ramp, by_code, source, desc, step in (
        ("pop_density", "人口密度", "population", "👥", "人/km²", "int", "log", RAMP, pop_density, "hk_censd_pop",
         "每區 2025 年中期人口估計除以區面積（平方公里），套用到該區全部陸地六邊形。"
         "人口與面積同出自政府統計處統計表 110-02001；離島與新界鄉郊的低密度與市區的高密度如實呈現。", None),
        ("emp_density", "就業密度", "economy", "💼", "人/km²", "int", "log", RAMP, emp_density, "hk_censd_econ",
         "每區 2025 年從業人數（業務機構統計，公務員除外）除以區面積（平方公里），套用到該區全部陸地六邊形。"
         "就業人數出自政府統計處統計表 215-16002；面積出自 110-02001。", None),
        ("edu_degree", "學位人口比例", "education", "🎓", "%", "pct", "linear", EDU_RAMP, edu_degree, "hk_censd_edu",
         "每區 2025 年 15 歲及以上陸上非住院人口中，最高教育程度為學位的比例，套用到該區全部陸地六邊形。"
         "數據出自政府統計處統計表 110-06812（家庭住戶統計調查）；中西區最高、葵青最低，高低相差近三倍。",
         0.05),
        ("income_median", "住戶收入中位數", "economy", "💵", "HK$", "money", "linear", INCOME_RAMP,
         income_median, "hk_censd_income",
         "每區 2025 年家庭住戶每月收入中位數（港元），套用到該區全部陸地六邊形。"
         "數據出自政府統計處統計表 130-06806（家庭住戶統計調查）；中西區最高、觀塘最低，相差近八成。", 5000),
        ("age_median", "年齡中位數", "population", "🎂", "歲", "int", "linear", AGE_RAMP, age_median, "hk_censd_age",
         "每區 2025 年陸上非住院人口的年齡中位數，套用到該區全部陸地六邊形。"
         "數據出自政府統計處統計表 110-06831（家庭住戶統計調查）；黃大仙最高、離島最低。", 2),
    ):
        vals = [v for v in by_code.values() if isinstance(v, (int, float)) and v > 0]
        if not vals:
            raise ValueError(f"lenses: no finite values for {lid}")
        if scale == "log":
            values = _per_cell(world, {c: (None if v is None else int(round(v))) for c, v in by_code.items()})
            domain = _nice_bounds(vals)
        elif fmt == "pct":
            values = _per_cell(world, {c: (None if v is None else round(v, 4)) for c, v in by_code.items()})
            domain = _pct_bounds(vals)
        else:
            values = _per_cell(world, {c: (None if v is None else int(round(v))) for c, v in by_code.items()})
            domain = _linear_bounds(vals, step)
        lenses.append({
            "id": lid,
            "name": name,
            "group": group,
            "emoji": emoji,
            "unit": unit,
            "format": fmt,
            "scale": scale,
            "ramp": ramp,
            "domain": domain,
            "values": values,
            "description": desc,
            "source": source,
        })

    write_web("lenses.json", {
        "vintage": "政府統計處 2025 年中期人口估計、業務機構統計、教育程度、住戶收入及年齡中位數統計"
                   "（110-02001、215-16002、110-06812、130-06806、110-06831）",
        "groups": [
            {"id": "population", "name": "人口"},
            {"id": "economy", "name": "經濟"},
            {"id": "education", "name": "教育"},
        ],
        "lenses": lenses,
        "note": ("透鏡以區議會分區為單位：同一區的陸地六邊形取同一數值；水域與境外格留空（null，非 0）。"
                 "樓價／租金與交通流量沒有開放的區級數據，未納入本版。"),
    })
    print(f"    {len(lenses)} lenses: " + ", ".join(f"{l['name']} {l['domain'][0]:,}–{l['domain'][1]:,}" for l in lenses))


def check(web_dir: Path) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    p = Path(web_dir) / "lenses.json"
    if not p.exists():
        return [("NOTE", "lenses.json missing (run: uv run python -m pipeline build lenses)")]
    try:
        doc = json.loads(p.read_text())
        wp = Path(web_dir) / "world.json"
        size = 0
        if wp.exists():
            g = json.loads(wp.read_text()).get("grid") or {}
            size = int(g.get("cols", 0)) * int(g.get("rows", 0))
        lenses = doc.get("lenses") or []
        if len(lenses) < 2:
            out.append(("FAIL", f"lenses.json has {len(lenses)} lenses, expected at least 2"))
        for l in lenses:
            vals = l.get("values")
            if not isinstance(vals, list) or (size and len(vals) != size):
                out.append(("FAIL", f"lens {l.get('id')}: values length {len(vals) if isinstance(vals, list) else '?'}, expected {size or 'grid size'}"))
            dom = l.get("domain")
            if not (isinstance(dom, list) and len(dom) == 2 and 0 < dom[0] < dom[1]):
                out.append(("FAIL", f"lens {l.get('id')}: bad domain {dom}"))
        have = {l.get("id") for l in lenses}
        if {"pop_density", "emp_density", "edu_degree", "income_median", "age_median"} <= have and not out:
            out.append(("PASS", f"lenses: {len(lenses)} district lenses, full grid coverage"))
    except (ValueError, OSError) as exc:
        out.append(("FAIL", f"lenses.json unreadable: {exc}"))
    return out
