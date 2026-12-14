"""Public services: hospitals, fire stations and police stations from official Hong Kong rosters.

Sources (all open, no API key):

* **Hospital Authority** — `facility-hosp.json` from the HA open-data page listed on data.gov.hk
  (dataset `hospital-hadata-health-care-facilities`). 44 hospitals/institutions with English and
  Traditional Chinese names, addresses, A&E service flag and WGS-84 coordinates. We keep the actual
  hospitals (name contains 醫院 / Hospital): 39 public hospitals.
* **Department of Health** — the licensed private hospitals in the Private Healthcare Facilities
  Ordinance list (dataset `hk-dh-dh_hq-dh-orphf-phl`, Traditional Chinese CSV). 14 private hospitals
  with addresses, coordinates and bed counts.
* **Fire Services Department** — the Fire Station dataset (`hk-fsd-fsd1-fsdfirestation`) through the
  CSDI ArcGIS REST service `hkfsd_rcd_1634798867463_89696`. 95 stations; fireboat stations, sea-rescue
  berths and the old Tai O station are excluded, leaving 85 land fire stations.
* **Hong Kong Police Force** — Locations of Police Stations (Districts / Divisions)
  (`hk-hkpf-asdp-locations-of-police-stations`) through CSDI service
  `police_rcd_1639562064290_95464`. 40 stations; the two sub-divisions (Stanley, Peak) are excluded,
  leaving 38 district/division stations.

The data.gov.hk package metadata is downloaded too, so the Almanac cites the dataset pages and the
dated file URLs. Coordinates are published WGS-84; the map's 500 m hexes make any residual datum
difference negligible. No staffing, response-time or vehicle-count figures are published per site, so
those stay out of the data (null/absent, never 0).
"""

from __future__ import annotations

import csv
import json
import math
import urllib.parse
from pathlib import Path

from ..core.source import Source, SourceInfo

PKG_API = "https://data.gov.hk/en-data/api/3/action/package_show?id={}"
DATASETS = {
    "ha": "hospital-hadata-health-care-facilities",
    "fsd": "hk-fsd-fsd1-fsdfirestation",
    "hkpf": "hk-hkpf-asdp-locations-of-police-stations",
    "dh": "hk-dh-dh_hq-dh-orphf-phl",
}
# CSDI ArcGIS REST service ids (from the dataset pages). The server is open and needs no token.
CSDI_SERVICES = {
    "fsd": "hkfsd_rcd_1634798867463_89696",
    "hkpf": "police_rcd_1639562064290_95464",
}
HA_URL = "https://www.ha.org.hk/opendata/facility-hosp.json"
# Fallback if the data.gov.hk metadata cannot be parsed; the fetch step always tries the metadata first.
DH_FALLBACK_CSV = "https://www.dh.gov.hk/datagovhk/orphf/PH_Cap.633_20251217_tc.csv"
CSDI_QUERY = "https://portal.csdi.gov.hk/server/rest/services/common/{service}/FeatureServer/0/query"

# The official rosters are already HK-only; this frame filter simply drops malformed coordinates.
HK_BBOX = (22.10, 113.75, 22.60, 114.50)

FIRE_EXCLUDE = ("滅火輪", "Fireboat", "海上救援", "Sea Rescue", "Fireboat Base")
POLICE_EXCLUDE_EN = ("Sub-Division",)


def arcgis_url(service: str) -> str:
    q = urllib.parse.urlencode({
        "where": "1=1", "outFields": "*", "returnGeometry": "true", "outSR": "4326", "f": "json",
    })
    return f"{CSDI_QUERY.format(service=service)}?{q}"


def _clean(v) -> str | None:
    if v is None:
        return None
    s = str(v).replace("\xa0", " ").strip()
    return s or None


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _in_hk(lat: float | None, lon: float | None) -> bool:
    return lat is not None and lon is not None and HK_BBOX[0] <= lat <= HK_BBOX[2] and HK_BBOX[1] <= lon <= HK_BBOX[3]


def _dh_csv_url(path: Path) -> str:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        for r in d.get("result", {}).get("resources", []):
            if r.get("format") != "CSV":
                continue
            name = (r.get("name") or "").lower()
            if "traditional chinese" in name or r.get("inLanguage") == "zh-Hant":
                return r["url"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return DH_FALLBACK_CSV


# --- normalisers (pure functions, unit-tested) -------------------------------------------------

def ha_record(rec: dict) -> dict | None:
    name_tc, name_en = _clean(rec.get("institution_tc")), _clean(rec.get("institution_eng"))
    if not name_tc and not name_en:
        return None
    if not (("醫院" in (name_tc or "")) or ("Hospital" in (name_en or ""))):
        return None
    lat, lon = _num(rec.get("latitude")), _num(rec.get("longitude"))
    if not _in_hk(lat, lon):
        return None
    cluster_tc, cluster_en = _clean(rec.get("cluster_tc")), _clean(rec.get("cluster_eng"))
    ae = rec.get("with_AE_service_tc")
    return {
        "kind": "hospital", "name": name_tc or name_en, "name_en": name_en or name_tc,
        "address": _clean(rec.get("address_tc")), "address_en": _clean(rec.get("address_eng")),
        "operator": f"醫院管理局（{cluster_tc}）" if cluster_tc else "醫院管理局",
        "operator_en": f"Hospital Authority ({cluster_en})" if cluster_en else "Hospital Authority",
        "telephone": None, "beds": None, "ae": (str(ae).strip() == "是") if ae is not None else None,
        "lon": round(lon, 5), "lat": round(lat, 5), "source": "ha",
    }


def private_record(row: dict) -> dict | None:
    if (row.get("PHF_category_tc") or "").strip() != "醫院" and "醫院牌照" not in (row.get("Licence_type_tc") or ""):
        return None
    name_tc, name_en = _clean(row.get("PHF_name_tc")), _clean(row.get("PHF_name"))
    if not name_tc and not name_en:
        return None
    lat, lon = _num(row.get("Latitude")), _num(row.get("Longitude"))
    if not _in_hk(lat, lon):
        return None
    beds = _num(row.get("Num_HospitalBed"))
    return {
        "kind": "hospital", "name": name_tc or name_en, "name_en": name_en or name_tc,
        "address": _clean(row.get("PHF_address_tc")), "address_en": _clean(row.get("PHF_address")),
        "operator": "私營醫院（衞生署牌照）", "operator_en": "Private hospital (DH licence)",
        "telephone": _clean(row.get("Phone")), "beds": int(beds) if beds and beds > 0 else None, "ae": None,
        "lon": round(lon, 5), "lat": round(lat, 5), "source": "dh",
    }


def _feature_point(feature: dict, lat_key: str, lon_key: str) -> tuple[float | None, float | None]:
    a = feature.get("attributes") or {}
    g = feature.get("geometry") or {}
    lat = _num(a.get(lat_key)) if lat_key else None
    lon = _num(a.get(lon_key)) if lon_key else None
    if lat is None:
        lat = _num(g.get("y"))
    if lon is None:
        lon = _num(g.get("x"))
    return lat, lon


def fire_record(feature: dict) -> dict | None:
    a = feature.get("attributes") or {}
    name_tc, name_en = _clean(a.get("Name_TC")), _clean(a.get("Name_ENG"))
    if not name_tc and not name_en:
        return None
    blob = f"{name_tc or ''} {name_en or ''}"
    if any(bad in blob for bad in FIRE_EXCLUDE) or "(Old)" in blob or "（舊" in blob:
        return None
    lat, lon = _feature_point(feature, "Latitude", "Longitude")
    if not _in_hk(lat, lon):
        return None
    return {
        "kind": "fire_station", "name": name_tc or name_en, "name_en": name_en or name_tc,
        "address": _clean(a.get("Address_TC")), "address_en": _clean(a.get("Address_ENG")),
        "operator": "消防處", "operator_en": "Fire Services Department",
        "telephone": _clean(a.get("Telephone")), "beds": None, "ae": None,
        "lon": round(lon, 5), "lat": round(lat, 5), "source": "fsd",
        "district": _clean(a.get("District_TC")),
    }


def police_record(feature: dict) -> dict | None:
    a = feature.get("attributes") or {}
    name_tc, name_en = _clean(a.get("NAME_TC")), _clean(a.get("NAME_EN"))
    if not name_tc and not name_en:
        return None
    if any(bad in (name_en or "") for bad in POLICE_EXCLUDE_EN):
        return None
    lat, lon = _feature_point(feature, "LATITUDE", "LONGITUDE")
    if not _in_hk(lat, lon):
        return None
    return {
        "kind": "police_station", "name": name_tc or name_en, "name_en": name_en or name_tc,
        "address": _clean(a.get("ADDRESS_TC")), "address_en": _clean(a.get("ADDRESS_EN")),
        "operator": "香港警務處", "operator_en": "Hong Kong Police Force",
        "telephone": _clean(a.get("Telephone_TC")), "beds": None, "ae": None,
        "lon": round(lon, 5), "lat": round(lat, 5), "source": "hkpf",
        "district": _clean(a.get("Area_TC")),
    }


def _norm_name(s: str | None) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def dedupe(records: list[dict]) -> list[dict]:
    """Drop a second record for the same kind, name and place (official files should not overlap, but a
    station can appear under a slightly different name). The first, more complete record wins."""
    out: list[dict] = []
    for r in records:
        dup = False
        for o in out:
            if o["kind"] != r["kind"]:
                continue
            if abs(o["lat"] - r["lat"]) > 0.0025 or abs(o["lon"] - r["lon"]) > 0.0025:
                continue
            a, b = _norm_name(o["name"]), _norm_name(r["name"])
            if a == b or (a and b and (a in b or b in a)):
                dup = True
                break
        if not dup:
            out.append(r)
    return out


class HkServices(Source):
    info = SourceInfo(
        id="hk_services",
        title="醫院、消防局與警署（醫院管理局／衞生署／消防處／香港警務處，data.gov.hk）",
        publisher="醫院管理局、衞生署、消防處、香港警務處（經 data.gov.hk 及空間數據共享平台）",
        homepage="https://data.gov.hk/",
        license="data.gov.hk／空間數據共享平台的政府部門公開名冊（使用須遵守 data.gov.hk 及相關部門的條款）",
        description="醫院：醫院管理局《醫院／機構目錄》中的醫院，加上衞生署《私營醫療機構條例》持牌私營醫院名單；"
        "消防局：消防處消防局名單（不計滅火輪消防局、海上救援局及舊大澳消防局）；"
        "警署：警務處區／分區警署名單（不計兩個 sub-division）。全部取官方名稱、地址與 WGS-84 座標。"
        "不含醫護人手、消防車數、警力或回應時間（官方沒有逐站開放數據）。",
        used_for=["地圖：醫院", "地圖：消防局", "地圖：警署", "公共服務數量"],
    )

    def fetch(self, force: bool = False) -> None:
        for key, dsid in DATASETS.items():
            self.download(PKG_API.format(dsid), f"pkg/{key}.json", force=force)
        self.download(HA_URL, "data/ha_hospitals.json", force=force)
        for key, service in CSDI_SERVICES.items():
            self.download(arcgis_url(service), f"data/{key}.json", force=force, timeout=120)
        dh_url = _dh_csv_url(self.raw_dir / "pkg" / "dh.json")
        self.download(dh_url, "data/private_hospitals.csv", force=force, timeout=120)

    def process(self) -> dict:
        base = self.raw_dir / "data"
        records: list[dict] = []

        ha = json.loads((base / "ha_hospitals.json").read_text(encoding="utf-8"))
        records += [r for r in (ha_record(x) for x in ha) if r]

        with (base / "private_hospitals.csv").open(encoding="utf-8-sig", newline="") as f:
            records += [r for r in (private_record(x) for x in csv.DictReader(f)) if r]

        for key, normaliser in (("fsd", fire_record), ("hkpf", police_record)):
            d = json.loads((base / f"{key}.json").read_text(encoding="utf-8"))
            if d.get("error"):
                raise ValueError(f"hk_services: CSDI {key} error: {d['error']}")
            records += [r for r in (normaliser(x) for x in d.get("features") or []) if r]

        records = dedupe(records)
        order = {"hospital": 0, "fire_station": 1, "police_station": 2}
        records.sort(key=lambda r: (order.get(r["kind"], 9), r["name"]))
        counts = {k: sum(1 for r in records if r["kind"] == k) for k in order}
        print(f"    hospitals {counts['hospital']}, fire stations {counts['fire_station']}, "
              f"police stations {counts['police_station']}")
        return {
            "vintage": "data.gov.hk 官方名冊（醫院管理局、衞生署、消防處、香港警務處）",
            "counts": counts,
            "facilities": records,
        }
