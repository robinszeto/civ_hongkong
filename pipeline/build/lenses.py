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
* 人口增長 2020–2025 — mid-year population change, 110-02001, linear on a diverging ramp (−7.4% Yau Tsim
  Mong to +9.0% Tuen Mun).
* 65 歲及以上比例 — share of the population aged 65+ (GHS, C&SD 110-06811), 2025, linear (17.4% Islands to
  27.1% Eastern).
* 自置居所住戶比例 — owner-occupier households (GHS, C&SD 130-06803), 2025, linear (30.7% Kwun Tong to
  64.3% Sai Kung).
* 金融及專業服務就業比例 — finance/insurance (K) + professional/scientific (M) jobs as a share of all
  persons engaged (BESS, C&SD 215-16002), 2025, linear (1.2% Islands to 47.0% Central and Western).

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
            "hk_censd_age", "hk_censd_tenure"]
PRODUCES = ["lenses.json"]

# Warm ramp shared by the two density lenses (light → dark red), readable on the parchment map.
RAMP = ["#f5eed9", "#efd79a", "#e0a75e", "#ca6f45", "#9c4033", "#5a2024"]
# Cool ramp for education (fractions of the population), so it does not read as another density layer.
EDU_RAMP = ["#eef3f5", "#c9dde6", "#8fbccc", "#5596b3", "#2d6f95", "#123f63"]
# Gold ramp for money and violet for age, keeping the lenses visually distinct.
INCOME_RAMP = ["#f7f1dc", "#ecdcae", "#dcc078", "#c79a4a", "#a9742d", "#7a4a1b"]
AGE_RAMP = ["#f1eef5", "#d9d1e3", "#b9aacb", "#957fb0", "#705992", "#4a3566"]
# Diverging red → neutral → green for population change (negative → positive); 7 stops put the
# neutral colour exactly at 0% on a symmetric domain.
GROWTH_RAMP = ["#8c3b36", "#b85f4c", "#dda58c", "#efe9d6", "#c2d6ae", "#8fb174", "#557a42"]
# Rose for the 65+ share, terracotta for tenure and teal for the finance/professional share.
OLDAGE_RAMP = ["#f7edf0", "#e8ccd6", "#d3a4b6", "#b57690", "#8e4d6a", "#5e2f45"]
TENURE_RAMP = ["#f5eee7", "#e4d0bf", "#cfae90", "#b48863", "#8d603e", "#5f3c22"]
FINANCE_RAMP = ["#e9f3f1", "#c5ded9", "#96c3bc", "#60a29b", "#337b76", "#155150"]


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


def _linear_bounds(values: list[float], step: float) -> list[float]:
    """Linear display domain rounded outward to a round step (income HK$5,000; age 2 years; shares 0.05).

    Keeps integers as integers, and fractions at six decimals so 0.1 does not become 0.30000000000000004.
    """
    lo = math.floor(min(values) / step) * step
    hi = math.ceil(max(values) / step) * step
    if hi <= lo:
        hi = lo + step

    def clean(v: float):
        return int(v) if abs(v - round(v)) < 1e-9 else round(v, 6)

    return [clean(lo), clean(hi)]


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
    pop_growth = {c: by_id[c].get("growth") for c in codes}
    old_age = {}
    owner_occupier = {}
    finance_professional = {}
    for c in codes:
        age_share = ((by_id[c].get("age") or {}).get("share") or {}).get("age_65_plus")
        old_age[c] = age_share / 100 if isinstance(age_share, (int, float)) else None
        tenure_share = ((by_id[c].get("tenure") or {}).get("share") or {}).get("owner")
        owner_occupier[c] = tenure_share / 100 if isinstance(tenure_share, (int, float)) else None
        jobs, employed = by_id[c].get("jobs") or {}, by_id[c].get("employed")
        # a missing BESS section means null, never 0 (the rule yields.py follows for the same table)
        k, m = jobs.get("K"), jobs.get("M")
        if isinstance(employed, (int, float)) and employed > 0 \
                and isinstance(k, (int, float)) and isinstance(m, (int, float)):
            finance_professional[c] = (k + m) / employed
        else:
            finance_professional[c] = None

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
        ("pop_growth", "人口增長（2020–2025）", "population", "📈", "%", "pct", "linear", GROWTH_RAMP,
         pop_growth, "hk_censd_pop",
         "每區 2020 年中至 2025 年中的人口變化率（中期人口估計 110-02001），套用到該區全部陸地六邊形。"
         "屯門、北區及離島增長最快，油尖旺、灣仔與東區下跌；顏色以 0% 為中性分界。", 0.05),
        ("old_age_share", "65 歲及以上比例", "population", "🧓", "%", "pct", "linear", OLDAGE_RAMP,
         old_age, "hk_censd_age",
         "每區 2025 年 65 歲及以上人口佔全區人口的比例，套用到該區全部陸地六邊形。"
         "數據出自政府統計處統計表 110-06811（家庭住戶統計調查）；東區與黃大仙最高、離島最低。", 0.02),
        ("owner_occupier", "自置居所住戶比例", "housing", "🏠", "%", "pct", "linear", TENURE_RAMP,
         owner_occupier, "hk_censd_tenure",
         "每區 2025 年自置居所住戶佔全部家庭住戶的比例，套用到該區全部陸地六邊形。"
         "數據出自政府統計處統計表 130-06803；西貢與東區最高、觀塘與葵青最低（租住包括公營租住房屋）。",
         0.05),
        ("finance_professional", "金融及專業服務就業比例", "economy", "🏦", "%", "pct", "linear", FINANCE_RAMP,
         finance_professional, "hk_censd_econ",
         "每區 2025 年金融及保險（K）與專業、科學及技術（M）行業從業人數佔全部從業人數的比例，"
         "套用到該區全部陸地六邊形。就業數字出自政府統計處業務機構統計 215-16002；"
         "中西區與灣仔最高，離島及新界西北最低。", 0.1),
    ):
        vals = [v for v in by_code.values() if isinstance(v, (int, float)) and math.isfinite(v)]
        if not vals:
            raise ValueError(f"lenses: no finite values for {lid}")
        if scale == "log":
            if min(vals) <= 0:
                raise ValueError(f"lenses: log lens {lid} has non-positive values")
            values = _per_cell(world, {c: (None if v is None else int(round(v))) for c, v in by_code.items()})
            domain = _nice_bounds(vals)
        elif fmt == "pct":
            values = _per_cell(world, {c: (None if v is None else round(v, 4)) for c, v in by_code.items()})
        else:
            values = _per_cell(world, {c: (None if v is None else int(round(v))) for c, v in by_code.items()})
        if scale != "log":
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
        "vintage": "政府統計處 2025 年中期人口估計、業務機構統計、教育程度、住戶收入、年齡、居住權及"
                   "人口增長統計（110-02001、215-16002、110-06812、130-06806、110-06831、110-06811、130-06803）",
        "groups": [
            {"id": "population", "name": "人口"},
            {"id": "economy", "name": "經濟"},
            {"id": "education", "name": "教育"},
            {"id": "housing", "name": "房屋"},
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
        doc = json.loads(p.read_text(encoding="utf-8"))
        wp = Path(web_dir) / "world.json"
        size = 0
        if wp.exists():
            g = json.loads(wp.read_text(encoding="utf-8")).get("grid") or {}
            size = int(g.get("cols", 0)) * int(g.get("rows", 0))
        lenses = doc.get("lenses") or []
        if len(lenses) < 2:
            out.append(("FAIL", f"lenses.json has {len(lenses)} lenses, expected at least 2"))
        for l in lenses:
            vals = l.get("values")
            if not isinstance(vals, list) or (size and len(vals) != size):
                out.append(("FAIL", f"lens {l.get('id')}: values length {len(vals) if isinstance(vals, list) else '?'}, expected {size or 'grid size'}"))
            dom = l.get("domain")
            if not (isinstance(dom, list) and len(dom) == 2 and dom[0] < dom[1]):
                out.append(("FAIL", f"lens {l.get('id')}: bad domain {dom}"))
            elif l.get("scale") == "log" and dom[0] <= 0:
                out.append(("FAIL", f"lens {l.get('id')}: log domain must start above 0: {dom}"))
        have = {l.get("id") for l in lenses}
        want = {"pop_density", "emp_density", "edu_degree", "income_median", "age_median",
                "pop_growth", "old_age_share", "owner_occupier", "finance_professional"}
        if want <= have and not out:
            out.append(("PASS", f"lenses: {len(lenses)} district lenses, full grid coverage"))
    except (ValueError, OSError) as exc:
        out.append(("FAIL", f"lenses.json unreadable: {exc}"))
    return out
