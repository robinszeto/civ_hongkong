"""Power plants in Hong Kong from the Global Energy Monitor Global Integrated Power Tracker (GIPT).

Global Energy Monitor (CC BY 4.0) publishes the data behind its public tracker maps as plain files on its
CDN; the map's ``config.js`` names the current file, so fetch reads the config first and falls back to the
pinned file below. GIPT records every power unit above its size floors (coal, oil/gas, nuclear, hydro incl.
pumped storage, wind, utility-scale solar, bioenergy, geothermal), one row per unit, with ``country-area1``
(Hong Kong is filed as "Hong Kong"), status, fuel, tech, nameplate capacity, coordinates, owner and years.

Only **operating** units are kept, aggregated per (GEM project id, fuel) — the same rules as chinaciv's
cn_energy, minus the mine/field trackers (Hong Kong has no commercial mines or oil & gas fields worth
mapping; the app says so instead of showing an empty layer with no explanation). Fuel mapping: coal → coal;
oil/gas → gas when the fuel list names fossil gas/LNG or is empty, oil when only fossil liquids; hydropower →
hydro (pumped_storage for that tech); wind; utility-scale solar; bioenergy → biomass (this is how GEM files
waste-to-energy and biogas plants); geothermal.

Names: GEM's English name; Chinese names are not published by GEM for Hong Kong plants, so the builder uses
the English name (the Almanac notes this). Coordinates are WGS-84 as published.
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict

from ..core.source import Source, SourceInfo

GEM_MAPS = "https://globalenergymonitor.github.io/interim-maps/trackers"
GEM_CDN = "https://publicgemdata.nyc3.cdn.digitaloceanspaces.com"
TRACKER = "integrated-power"
PINNED = f"{GEM_CDN}/Current_maps/integrated-power/2026-09/integrated_map_2026-09.csv"
TRACKER_NAME = "Global Integrated Power Tracker"
AREA = "Hong Kong"

_SHARE = re.compile(r"\s*\[[^\]]*\]")


def _num(v):
    if v is None:
        return None
    s = str(v).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _year(v):
    n = _num(v)
    return int(n) if n is not None and 1850 <= n <= 2100 else None


def _owner(v: str):
    s = _SHARE.sub("", v or "").strip(" ;")
    return s or None


def plant_fuel(asset_type: str, tech: str, fuel: str):
    """Map a GIPT unit (asset-type, tech-type, fuel) to our fuel id."""
    a, t, f = (asset_type or "").strip().lower(), (tech or "").strip().lower(), (fuel or "").strip().lower()
    if a == "coal":
        return "coal"
    if a == "oil/gas":
        if not f or "fossil gas" in f or "lng" in f or "coalbed" in f:
            return "gas"
        if "fossil liquids" in f:
            return "oil"
        return "other"
    if a == "nuclear":
        return "nuclear"
    if a == "hydropower":
        return "pumped_storage" if t == "pumped storage" else "hydro"
    if a == "wind":
        return "wind"
    if a == "utility-scale solar":
        return "solar"
    if a == "bioenergy":
        return "biomass"
    if a == "geothermal":
        return "geothermal"
    return None


class HkEnergy(Source):
    info = SourceInfo(
        id="hk_energy",
        title="香港的發電廠（Global Energy Monitor 全球綜合電力追蹤）",
        publisher="Global Energy Monitor（全球能源監測）",
        homepage="https://globalenergymonitor.org/projects/global-integrated-power-tracker/",
        license="Global Energy Monitor 數據 CC BY 4.0",
        description="Global Energy Monitor《全球綜合電力追蹤》（GIPT）地圖數據中 country-area1 為 Hong Kong 的運行中機組，"
        "逐機組記錄（煤電、氣電、油電、核電、水電、風電、集中式光伏、生物質／垃圾發電、地熱），按電廠（GEM 項目編號）與燃料"
        "彙總裝機容量（兆瓦，銘牌容量），投產年取最早機組。GEM 不追蹤儲能電站。廠名為 GEM 英文名（GEM 未發布港股中文廠名）。"
        "坐標為 WGS-84，未作轉换。",
        used_for=["資源：發電廠（按燃料）", "分區發電裝機統計"],
    )

    def _data_url(self, force: bool) -> str:
        try:
            path = self.download(f"{GEM_MAPS}/{TRACKER}/config.js", f"gem/config_{TRACKER}.js", force=force)
            m = re.search(r"""(?m)^\s*(?:csv|geojson)\s*:\s*['"]([^'"]+)['"]""", path.read_text(encoding="utf-8"))
            if m and m.group(1).startswith("https://"):
                return m.group(1)
        except Exception as exc:
            print(f"      {TRACKER}: config.js not usable ({exc}); using the pinned file")
        return PINNED

    def _local(self) -> str:
        cfg = self.raw_dir / "gem" / f"config_{TRACKER}.js"
        url = PINNED
        if cfg.exists():
            m = re.search(r"""(?m)^\s*(?:csv|geojson)\s*:\s*['"]([^'"]+)['"]""", cfg.read_text(encoding="utf-8"))
            if m and m.group(1).startswith("https://"):
                url = m.group(1)
        return f"gem/{url.rsplit('/', 1)[-1]}"

    def fetch(self, force: bool = False) -> None:
        url = self._data_url(force)
        self.download(url, f"gem/{url.rsplit('/', 1)[-1]}", force=force)

    def process(self) -> dict:
        local = self._local()
        if not (self.raw_dir / local).exists():
            # _local() re-reads the cached config.js, which can name a newer release than the CSV that
            # was actually downloaded (e.g. config refreshed but the CSV fetch failed): fail with a fix.
            raise FileNotFoundError(f"hk_energy: {local} not cached (config.js names a newer release); "
                                    f"run: uv run python -m pipeline fetch hk_energy")
        files = [local]
        cfg = self.raw_dir / "gem" / f"config_{TRACKER}.js"
        if cfg.exists():
            files.append(f"gem/config_{TRACKER}.js")
        groups: dict[tuple, list] = defaultdict(list)
        n_hk = 0
        with open(self.raw_dir / local, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                # DictReader fills short rows with None, so .get(key, "") is not enough — coerce to ""
                if r.get("country-area1") != AREA or (r.get("status") or "").strip().lower() != "operating":
                    continue
                n_hk += 1
                fuel = plant_fuel(r.get("asset-type"), r.get("tech-type"), r.get("fuel"))
                lat, lon = _num(r.get("Latitude")), _num(r.get("Longitude"))
                if fuel is None or lat is None or lon is None:
                    continue
                groups[(r.get("project-id") or r.get("name"), fuel)].append(r)
        plants = []
        for (pid, fuel), units in groups.items():
            caps = [_num(u.get("capacity")) for u in units]
            known = [c for c in caps if c is not None]
            big = max(units, key=lambda u: _num(u.get("capacity")) or 0)
            years = [y for y in (_year(u.get("start-year")) for u in units) if y]
            plants.append({
                "name": None,  # GEM publishes no Chinese names for HK plants; the builder uses name_en
                "name_en": big.get("name") or None,
                "fuel": fuel,
                "capacity_mw": round(sum(known), 1) if known else None,
                "year": min(years) if years else None,
                "year_last": max(years) if years else None,
                "units": len(units),
                "owner": _owner(big.get("owner", "")),
                "status": "operating",
                "lon": round(_num(big["Longitude"]), 5),
                "lat": round(_num(big["Latitude"]), 5),
                "area": AREA,
                "gem_id": pid,
                "src": "gem_gipt",
            })
        plants.sort(key=lambda p: (-(p["capacity_mw"] or 0), p["name_en"] or ""))
        m = re.search(r"(\d{4}-\d{2})", local)
        print(f"      {n_hk} operating HK units → {len(plants)} plants")
        return {
            "vintage": f"Global Energy Monitor {TRACKER_NAME}（{m.group(1) if m else '?'} 版地圖數據）",
            "plants": plants,
            "_files": files,
        }