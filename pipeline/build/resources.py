"""Tile resources (Hong Kong): power plants from the Global Energy Monitor GIPT (docs/HK_PLAN.md §5.6).

Hong Kong has no commercial mines and no oil & gas fields worth mapping — the app says so instead of showing
an empty layer with no explanation (see RULE). What there is: power plants. GEM's Global Integrated Power
Tracker records every operating unit above its size floors; hk_energy aggregates them per (project, fuel)
with nameplate capacity. Every plant GEM tracks for Hong Kong is shown (no extra MW threshold — HK's fleet
is small: Castle Peak, Lamma, and the waste-to-energy / solar / biogas plants of the IEE parks).

Item schema follows chinaciv's resources.json: {type, name, name_en, x, y, cell, value, detail, state,
county, cbsa}; `state` = the district code holding the site, `county` is always null (no county tier),
`cbsa` = the district code (banner city). `value` in MW (nameplate, operating units only).
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from ..core import hk
from ..core.store import load_interim, write_web
from .locate import Locator

REQUIRES = ["_world", "hk_energy", "cities.json"]
PRODUCES = ["resources.json"]

# type → (name, category, emoji, colour, unit, description). Only types with items are published.
TYPES = {
    "coal_plant": ("煤電廠", "energy", "🏭", "#8a8378", "MW",
                   "燃煤發電廠（GEM 追蹤的在運行機組，銘牌容量合計，兆瓦）。"),
    "gas_plant": ("燃氣發電廠", "energy", "🔥", "#d9823b", "MW",
                  "燃氣發電廠（GEM 追蹤的在運行機組，銘牌容量合計，兆瓦）。"),
    "oil_plant": ("油電廠", "energy", "🛢️", "#b08968", "MW",
                  "燃油發電廠（GEM 追蹤的在運行機組，銘牌容量合計，兆瓦）。"),
    "solar": ("太陽能發電站", "energy", "☀️", "#e8d44d", "MW",
              "大型太陽能發電站（GEM 追蹤，銘牌容量，兆瓦）。"),
    "biomass": ("生物質／廢物發電廠", "energy", "♻️", "#7fbf3f", "MW",
                "生物質或廢物發電廠（GEM bioenergy 類，銘牌容量，兆瓦）。"),
    "wind": ("風力發電場", "energy", "🌀", "#4fa3e0", "MW",
             "風力發電場（GEM 追蹤，銘牌容量，兆瓦）。"),
    "hydro": ("水電站", "energy", "💧", "#3a80b0", "MW",
              "水電站（GEM 追蹤，銘牌容量，兆瓦）。"),
    "nuclear": ("核電廠", "energy", "☢️", "#e8d44d", "MW",
                "核電廠（GEM 追蹤的在運行機組，銘牌容量，兆瓦）。"),
}
FUEL_TYPE = {"coal": "coal_plant", "gas": "gas_plant", "oil": "oil_plant", "solar": "solar",
             "biomass": "biomass", "wind": "wind", "hydro": "hydro", "nuclear": "nuclear",
             "pumped_storage": "hydro", "geothermal": "hydro", "other": "gas_plant"}

RULE = ("發電廠為 Global Energy Monitor《全球綜合電力追蹤》（GIPT）所追蹤的全部在運行機組（country-area1 = Hong Kong），"
        "按電廠（GEM 項目編號）與燃料彙總，容量為各機組銘牌容量之和（兆瓦）。GEM 不追蹤儲能電站。"
        "本港沒有商業礦山與油氣田，因此此層只有發電廠。廠名為 GEM 英文名（GEM 未發布港股中文廠名）。")

SUMMARY_NOTE = "只統計地圖上顯示的發電廠（GEM 追蹤的全部在運 HK 機組），並非全港全部裝機容量（GEM 門檻以下的小機組未計入）。"


def build() -> None:
    world = load_interim("_world")
    energy = load_interim("hk_energy")
    loc = Locator(world)

    items = []
    for plant in energy.get("plants") or []:
        fuel = plant.get("fuel")
        rtype = FUEL_TYPE.get(fuel)
        if rtype is None:
            continue
        lon, lat = plant.get("lon"), plant.get("lat")
        if lon is None or lat is None:
            continue
        x, y, cell = loc.place(lon, lat, rings=3)
        if cell < 0:
            continue
        xs, ys = loc.settle(x, y, cell)
        cap = plant.get("capacity_mw")
        bits = []
        if plant.get("year"):
            bits.append(f"commissioned {plant['year']}")
        if plant.get("owner"):
            bits.append(plant["owner"])
        items.append({
            "type": rtype,
            "name": plant.get("name") or plant.get("name_en"),
            "name_en": plant.get("name_en"),
            "x": xs, "y": ys, "cell": cell,
            "value": round(cap) if isinstance(cap, (int, float)) else None,
            "detail": "; ".join(bits) or None,
            "state": loc.state_of(cell),
            "county": None,
            "cbsa": loc.city_of(cell),
        })
    type_order = list(TYPES)
    items.sort(key=lambda it: (type_order.index(it["type"]), -(it["value"] or 0)))
    types_out = []
    for tid in type_order:
        if any(it["type"] == tid for it in items):
            name, cat, emoji, color, unit, desc = TYPES[tid]
            types_out.append({"id": tid, "name": name, "category": cat, "emoji": emoji, "icon": f"r-{tid}",
                              "color": color, "unit": unit, "description": desc, "source": "hk_energy"})
    # summary
    national: dict[str, dict] = {}
    by_state: dict[str, dict] = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    for it in items:
        t = it["type"]
        national.setdefault(t, {"count": 0, "value": 0.0, "unit": TYPES[t][4]})
        national[t]["count"] += 1
        national[t]["value"] += it["value"] or 0
        if it.get("state"):
            s = by_state[it["state"]][t]
            s[0] += 1
            s[1] += it["value"] or 0
    for t in national:
        national[t]["value"] = round(national[t]["value"])
    states_out = {code: {t: {"count": c, "value": round(v), "unit": TYPES[t][4]} for t, (c, v) in types.items()}
                  for code, types in by_state.items()}
    write_web("resources.json", {
        "vintage": energy.get("vintage"),
        "rule": RULE,
        "sources": ["hk_energy"],
        "types": types_out,
        "items": items,
        "summary": {"note": SUMMARY_NOTE, "national": national, "states": states_out},
    })
    print(f"    resources.json: {len(items)} power plants, types {[t['id'] for t in types_out]}")


def check(web_dir: Path) -> list[tuple[str, str]]:
    import json

    out: list[tuple[str, str]] = []
    p = Path(web_dir) / "resources.json"
    if not p.exists():
        return [("NOTE", "resources.json missing (run: uv run python -m pipeline build resources)")]
    res = json.loads(p.read_text(encoding="utf-8"))
    items = res.get("items") or []
    if not items:
        return [("NOTE", "resources.json has no items")]
    bad_state = [it.get("name") for it in items if it.get("state") not in hk.DISTRICTS]
    if bad_state:
        out.append(("FAIL", f"resources.json items with a non-district state: {bad_state}"))
    else:
        out.append(("PASS", f"resources.json: {len(items)} plants, all in a district"))
    names = {it.get("name_en") or "" for it in items}
    if not any("Lamma" in n for n in names):
        out.append(("WARN", "no Lamma power plant among the mapped plants"))
    else:
        out.append(("PASS", "Lamma power plant mapped"))
    zero = [it.get("name") for it in items if it.get("value") == 0]
    if zero:
        out.append(("WARN", f"plants with value 0 (should be null): {zero}"))
    return out