"""Public-services sites on the hex map: hospitals, fire stations and police stations.

`services.json` is built from `hk_services` (official Hospital Authority / Department of Health /
Fire Services Department / Hong Kong Police Force rosters via data.gov.hk and CSDI), placed with the
shared `Locator` (lon/lat → map km → hex → district). Sites are points, not polygons: at 0.5 km hexes
the official coordinates are far more precise than the grid.

The frontend draws them as three independent layers with their own switches:
醫院 at the region view; 消防局 and 警署 from a closer zoom (about 10 px per hex radius), so the 176
sites do not crowd the home view.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim, write_web
from .locate import Locator

REQUIRES = ["_world", "cities.json", "hk_services"]
PRODUCES = ["services.json"]

TYPES = [
    {
        "id": "hospital", "name": "醫院", "name_en": "Hospital", "icon": "fac-hospital",
        "color": "#b43a3a",
        "description": "醫院管理局轄下醫院，以及衞生署《私營醫療機構條例》持牌的私營醫院。"
                       "不包括診所、日間醫療中心、護養院及輸血服務中心。",
    },
    {
        "id": "fire_station", "name": "消防局", "name_en": "Fire Station", "icon": "fac-fire",
        "color": "#c2552a",
        "description": "消防處消防局（不包括滅火輪消防局、海上救援局及舊大澳消防局）。",
    },
    {
        "id": "police_station", "name": "警署", "name_en": "Police Station", "icon": "fac-police",
        "color": "#2f5f9e",
        "description": "警務處區／分區警署（不包括赤柱及山頂兩個 sub-division，也不包括警崗與報案中心）。",
    },
]

RULES = {
    "hospital": "醫院管理局《醫院／機構目錄》中名稱含「醫院」／Hospital 的醫院，加上衞生署持牌私營醫院。"
                "以官方 WGS-84 座標定位；同一醫院只取一次。",
    "fire_station": "消防處消防局名單；剔除滅火輪消防局、海上救援局、滅火輪基地及舊大澳消防局。",
    "police_station": "警務處區／分區警署名單；剔除兩個 sub-division（赤柱、山頂）。",
}
NOTES = {
    "hospital": "官方名冊沒有逐間醫院的急症室、病床或醫護人手開放數據；只有私營醫院名單提供病床數。"
                "本圖不顯示人手或輪候時間（缺席，非 0）。",
    "fire_station": "官方名冊沒有逐間消防局的消防車、人手或出動次數開放數據；本圖只顯示位置與名稱。"
                    "深圳灣消防局位於深圳灣港方口岸區（18 區界外），本圖沒有該處陸地格，列為未放置而非畫在海面。",
    "police_station": "官方名冊沒有逐間警署的警力或案件數字開放數據；本圖只顯示位置與名稱。",
}


def build() -> None:
    world = load_interim("_world")
    src = load_interim("hk_services")
    loc = Locator(world)
    type_ids = {t["id"] for t in TYPES}
    items = []
    unplaced = []
    for i, f in enumerate(src.get("facilities") or []):
        kind = f.get("kind")
        if kind not in type_ids:
            continue
        # Snap to the nearest district land hex (two rings). Official coordinates can sit on reclaimed
        # land that the 500 m land-cover grid calls water (Airport North/East, Chek Lap Kok, HZMB) or on
        # the Shenzhen Bay port enclave outside the 18 districts; the former move onto the airport island,
        # the latter is reported as unplaced instead of being drawn in the sea.
        x, y, cell = loc.place(float(f["lon"]), float(f["lat"]), rings=2)
        if cell < 0:
            unplaced.append({
                "type": kind, "name": f.get("name"), "name_en": f.get("name_en"),
                "lon": f.get("lon"), "lat": f.get("lat"),
                "reason": "沒有本港陸地格（深圳灣港方口岸區在 18 區界外）"
                          if "深圳灣" in (f.get("name") or "") else "沒有本港陸地格",
            })
            continue
        xs, ys = loc.settle(x, y, cell)
        items.append({
            "id": f"{kind}-{i + 1}", "type": kind,
            "name": f.get("name"), "name_en": f.get("name_en"),
            "address": f.get("address"), "address_en": f.get("address_en"),
            "operator": f.get("operator"), "operator_en": f.get("operator_en"),
            "telephone": f.get("telephone"), "beds": f.get("beds"), "ae": f.get("ae"),
            "x": xs, "y": ys, "cell": cell, "county": None,
            "cbsa": loc.city_of(cell), "state": loc.state_of(cell),
            "source": f.get("source"),
        })

    counts = {t["id"]: sum(1 for it in items if it["type"] == t["id"]) for t in TYPES}
    by_state: dict[str, dict[str, int]] = {}
    for it in items:
        st = it.get("state")
        if not st:
            continue
        row = by_state.setdefault(st, {t["id"]: 0 for t in TYPES})
        row[it["type"]] += 1

    write_web("services.json", {
        "version": 1,
        "vintage": src.get("vintage"),
        "sources": ["hk_services"],
        "rules": RULES,
        "notes": NOTES,
        "types": TYPES,
        "items": items,
        "unplaced": unplaced,
        "counts": counts,
        "states": by_state,
    })
    print(f"    {counts.get('hospital', 0)} hospitals, {counts.get('fire_station', 0)} fire stations, "
          f"{counts.get('police_station', 0)} police stations placed")
    if unplaced:
        print(f"    ! {len(unplaced)} official site(s) outside the district land, not drawn: "
              + "、".join(str(u.get("name")) for u in unplaced))


def check(web_dir: Path) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    p = Path(web_dir) / "services.json"
    if not p.exists():
        return [("NOTE", "services.json missing (run: uv run python -m pipeline build services)")]
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return [("FAIL", f"services.json unreadable: {exc}")]
    types = {t.get("id") for t in doc.get("types") or []}
    if types != {"hospital", "fire_station", "police_station"}:
        out.append(("FAIL", f"services.json types are {sorted(types)}, expected hospital/fire_station/police_station"))
    items = doc.get("items") or []
    counts = {t: sum(1 for it in items if it.get("type") == t) for t in types}
    for t, minimum in (("hospital", 30), ("fire_station", 60), ("police_station", 25)):
        n = counts.get(t, 0)
        if n < minimum:
            out.append(("WARN", f"services: {t} {n} < expected {minimum}+ (official roster or filter changed?)"))
        else:
            out.append(("PASS", f"services: {n} {t} sites"))
    bad = [it for it in items if not (isinstance(it.get("cell"), int) and it["cell"] >= 0)]
    if bad:
        out.append(("FAIL", f"services: {len(bad)} site(s) without a valid cell"))
    if items and not bad:
        out.append(("PASS", f"services: all {len(items)} sites placed on the hex grid"))
    unplaced = doc.get("unplaced") or []
    if unplaced:
        out.append(("NOTE", f"services: {len(unplaced)} official site(s) outside district land not drawn: "
                            + "、".join(str(u.get("name")) for u in unplaced)))
    return out
