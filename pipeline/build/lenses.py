"""District lenses (docs/DATA_CONTRACTS.md): population density and employment density.

The frontend lens machinery (web/js/ui/lenses.js, world.js applyLens) was inherited from usaciv/chinaciv
and left dormant in phase 1. This builder turns the district figures already computed for cities.json into
per-hex values: every land hex of a district carries the district's value; water and the mainland stay
null (the map greys them, never 0).

Lenses built here (the phase-2 list asked for these two; property prices/rents and traffic flow have no
open district dataset yet, so they are deliberately not faked):

* 人口密度 — mid-year population estimate ÷ district area (C&SD 110-02001), 2025.
* 就業密度 — persons engaged (Business Establishments Statistics, C&SD 215-16002) ÷ district area, 2025.

Both use a log colour scale: Hong Kong's district densities span two orders of magnitude (Islands ~1,100
people/km², Kwun Tong ~59,000).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "cities.json", "hk_censd_pop", "hk_censd_econ"]
PRODUCES = ["lenses.json"]

# Warm ramp shared by the two density lenses (light → dark red), readable on the parchment map.
RAMP = ["#f5eed9", "#efd79a", "#e0a75e", "#ca6f45", "#9c4033", "#5a2024"]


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

    lenses = []
    for lid, name, group, emoji, unit, by_code, source, desc in (
        ("pop_density", "人口密度", "population", "👥", "人/km²", pop_density, "hk_censd_pop",
         "每區 2025 年中期人口估計除以區面積（平方公里），套用到該區全部陸地六邊形。"
         "人口與面積同出自政府統計處統計表 110-02001；離島與新界鄉郊的低密度與市區的高密度如實呈現。"),
        ("emp_density", "就業密度", "economy", "💼", "人/km²", emp_density, "hk_censd_econ",
         "每區 2025 年從業人數（業務機構統計，公務員除外）除以區面積（平方公里），套用到該區全部陸地六邊形。"
         "就業人數出自政府統計處統計表 215-16002；面積出自 110-02001。"),
    ):
        vals = [v for v in by_code.values() if isinstance(v, (int, float)) and v > 0]
        if not vals:
            raise ValueError(f"lenses: no finite values for {lid}")
        values = _per_cell(world, {c: (None if v is None else int(round(v))) for c, v in by_code.items()})
        lenses.append({
            "id": lid,
            "name": name,
            "group": group,
            "emoji": emoji,
            "unit": unit,
            "format": "int",
            "scale": "log",
            "ramp": RAMP,
            "domain": _nice_bounds(vals),
            "values": values,
            "description": desc,
            "source": source,
        })

    write_web("lenses.json", {
        "vintage": "政府統計處 2025 年中期人口估計及業務機構統計（2025 年月度年平均）",
        "groups": [
            {"id": "population", "name": "人口"},
            {"id": "economy", "name": "經濟"},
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
        if {"pop_density", "emp_density"} <= have and not out:
            out.append(("PASS", f"lenses: {len(lenses)} district lenses, full grid coverage"))
    except (ValueError, OSError) as exc:
        out.append(("FAIL", f"lenses.json unreadable: {exc}"))
    return out
