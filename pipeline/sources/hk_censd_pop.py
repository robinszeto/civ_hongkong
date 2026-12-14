"""C&SD population statistics by district: land area, mid-year population, density, dependency ratio.

Census and Statistics Department (C&SD) publishes its statistical tables as open JSON through a stable API:

    https://www.censtatd.gov.hk/api/get.php?id=<table>&lang=en&full_series=1

Tables used (all official, no key):

* **110-02001** "Land area, land population and population density by District Council district" — annual
  mid-year estimates, 2002–2025 (latest). Service codes: LA (land area, sq km), MYPOPN_LAND (land-based
  mid-year population, thousands of persons), POPN_D (population density, persons per sq km). Dimension DC:
  the 18 district letters plus "" (Total). This is the app's population/area/density source for every district
  and for the territory total (the Total row), one consistent vintage (mid-2025).
* **110-06833** "Overall dependency ratio by District Council district" — annual, 2001–2025, compiled from the
  General Household Survey and the mid-year estimates. DEP_RATIO (overall) and DEP_RATIO_XFDH (excluding
  foreign domestic helpers), per 1,000 population aged 15–64.

Figures are stored exactly as published (population in thousands is converted to persons; densities and ratios
kept as published). `null` never stands in for 0.
"""

from __future__ import annotations

import json

from ..core import hk
from ..core.source import Source, SourceInfo

API = "https://www.censtatd.gov.hk/api/get.php"
TABLES = {"110-02001": "land area / mid-year population / density by district",
          "110-06833": "overall dependency ratio by district"}


def _fetch_table(source: Source, tid: str) -> dict:
    url = f"{API}?id={tid}&lang=en&full_series=1"
    path = source.download(url, f"{tid}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class HkCensdPop(Source):
    info = SourceInfo(
        id="hk_censd_pop",
        title="政府統計處分區人口統計表（110-02001 地面積／中期人口／人口密度；110-06833 扶養比）",
        publisher="香港特別行政區政府政府統計處（Census and Statistics Department）",
        homepage="https://www.censtatd.gov.hk/",
        license="香港特別行政區政府統計處開放數據（無須登記、無須 API 金鑰）",
        description="政府統計處統計表的開放 JSON 介面（api/get.php）。110-02001：各區議會分區的地方面積（平方公里）、"
        "地面中期人口（千人→人）與人口密度（每平方公里），每年（2002–2025，最新為 2025 年中期估計）；Total 列為全港合計。"
        "110-06833：各區綜合扶養比（每千名 15–64 歲人口），按家庭住戶統計調查及中期人口估計編製（2001–2025），"
        "另附不計外籍家庭傭工的版本。數字按發布原樣存儲；空缺記為 null，從不以 0 代替。",
        used_for=["分區人口（中期估計）", "分區地面積與人口密度", "全港人口合計", "人口增長（2020→2025）", "分區扶養比"],
    )

    def fetch(self, force: bool = False) -> None:
        for tid in TABLES:
            _fetch_table(self, tid)

    def process(self) -> dict:
        year = hk.STATS_YEAR
        districts: dict[str, dict] = {}
        total: dict = {"pop_series": {}, "area_series": {}, "density_series": {}}

        # --- 110-02001: area / population / density -------------------------------------------
        t1 = _fetch_table(self, "110-02001")
        note1 = "；".join(t1["header"].get("tablenote") or [])
        for row in t1["dataSet"]:
            dc = row.get("DC") or ""
            if dc != "" and dc not in hk.DISTRICTS:
                continue  # skip HK / KLN / NT aggregate rows
            rec = total if dc == "" else districts.setdefault(
                dc, {"pop_series": {}, "area_series": {}, "density_series": {}})
            period = int(row["period"])
            sv = row["sv"]
            fig = row["figure"]
            if fig is None or isinstance(fig, str):
                continue  # C&SD nulls/suppresses some estimates; skip instead of crashing the whole source
            if sv == "LA":
                rec["area_series"][period] = fig
            elif sv == "MYPOPN_LAND":
                rec["pop_series"][period] = int(round(fig * 1000))  # thousands → persons
            elif sv == "POPN_D":
                rec["density_series"][period] = fig
        for rec in list(districts.values()) + [total]:
            pop = rec.get("pop_series", {})
            rec["pop"] = pop.get(year)
            rec["pop_year"] = year if year in pop else None
            rec["area_km2"] = rec.get("area_series", {}).get(year)
            rec["density"] = rec.get("density_series", {}).get(year)
            rec["pop_series"] = {str(k): v for k, v in sorted(rec.get("pop_series", {}).items())}
            rec["area_series"] = {str(k): v for k, v in sorted(rec.get("area_series", {}).items())}
            rec["density_series"] = {str(k): v for k, v in sorted(rec.get("density_series", {}).items())}

        # --- 110-06833: dependency ratio --------------------------------------------------------
        t2 = _fetch_table(self, "110-06833")
        note2 = "；".join(t2["header"].get("tablenote") or [])
        for row in t2["dataSet"]:
            dc = row.get("DC") or ""
            if dc != "" and dc not in hk.DISTRICTS:
                continue
            rec = total if dc == "" else districts.get(dc)
            if rec is None:
                continue
            period = int(row["period"])
            key = "dep_ratio" if row["sv"] == "DEP_RATIO" else "dep_ratio_xfdh"
            fig = row["figure"]
            if fig is None or isinstance(fig, str):
                continue
            rec.setdefault(key + "_series", {})[period] = fig
        for rec in list(districts.values()) + [total]:
            for key in ("dep_ratio", "dep_ratio_xfdh"):
                ser = rec.get(key + "_series", {})
                rec[key] = ser.get(year)
                rec[key + "_year"] = year if year in ser else None
                rec[key + "_series"] = {str(k): v for k, v in sorted(ser.items())}

        missing = [c for c in hk.codes() if districts.get(c, {}).get("pop") is None]
        if missing:
            raise ValueError(f"hk_censd_pop: no {year} population for districts {missing}")
        print(f"    110-02001: {len(districts)} districts + total, mid-{year}; 110-06833 dependency ratios {year}")
        return {
            "vintage": f"政府統計處統計表 110-02001（中期人口估計，年度，最新 {year} 年）；110-06833（扶養比，最新 {year} 年）",
            "_files": [f"{t}.json" for t in TABLES],
            "year": year,
            "districts": districts,
            "total": total,
            "notes": {"110-02001": note1, "110-06833": note2},
            "units": {"area_km2": "平方公里", "pop": "人", "density": "人／平方公里", "dep_ratio": "每千名 15–64 歲人口"},
        }