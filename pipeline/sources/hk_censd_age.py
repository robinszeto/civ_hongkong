"""C&SD age statistics by district: median age and age structure, annual series.

Census and Statistics Department (C&SD), same open JSON API as the other district tables:

    https://www.censtatd.gov.hk/api/get.php?id=110-06831&lang=en&full_series=1
    https://www.censtatd.gov.hk/api/get.php?id=110-06811&lang=en&full_series=1

* **110-06831** "Median age of land-based non-institutional population and labour force by District Council
  district and sex" — annual, 2001–2025. This pipeline keeps the **median age of the population**
  (MED_AGE_POP), Total sex; the labour-force median stays in the published table.
* **110-06811** "Land-based non-institutional population by District Council district, sex and age" — annual,
  2001–2025. This pipeline keeps the **seven non-overlapping age bands** (0–14, 15–24, 25–34, 35–44, 45–54,
  55–64, 65+) as counts and percentage shares, Total sex. The table's overlapping "25–64" group is ignored so
  the bands sum to 100%.

Both tables are compiled from the General Household Survey and the mid-year population estimates. The GHS
covers the land-based non-institutional population (~99% of residents), excluding inmates of institutions and
people living on board vessels. District estimates carry sampling error; the Wan Chai / Eastern boundaries
changed in 2016, so those two districts are not strictly comparable across 2015.
"""

from __future__ import annotations

import json

from ..core import hk
from ..core.source import Source, SourceInfo

API = "https://www.censtatd.gov.hk/api/get.php"
MEDIAN_TABLE = "110-06831"
STRUCTURE_TABLE = "110-06811"

# Non-overlapping AGE code → (interim key, Traditional Chinese label).
BANDS = {
    "0-14": ("age_0_14", "0–14 歲"),
    "15-24": ("age_15_24", "15–24 歲"),
    "25-34": ("age_25_34", "25–34 歲"),
    "35-44": ("age_35_44", "35–44 歲"),
    "45-54": ("age_45_54", "45–54 歲"),
    "55-64": ("age_55_64", "55–64 歲"),
    "65_and_over": ("age_65_plus", "65 歲及以上"),
}


def _fetch_table(source: Source, tid: str) -> dict:
    url = f"{API}?id={tid}&lang=en&full_series=1"
    path = source.download(url, f"{tid}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class HkCensdAge(Source):
    info = SourceInfo(
        id="hk_censd_age",
        title="政府統計處分區年齡統計表（110-06831 年齡中位數；110-06811 年齡組別）",
        publisher="香港特別行政區政府政府統計處（Census and Statistics Department）",
        homepage="https://www.censtatd.gov.hk/",
        license="香港特別行政區政府統計處開放數據（無須登記、無須 API 金鑰）",
        description="政府統計處兩張分區年齡統計表的開放 JSON 介面。110-06831：按區議會分區及性別劃分的陸上非住院"
        "人口與勞動人口年齡中位數（2001–2025），本管線取總計（不分性別）的人口年齡中位數。110-06811：按區議會"
        "分區、性別及年齡劃分的人口（2001–2025），本管線取總計的五個不重疊年齡組別（0–14、15–24、25–34、"
        "35–44、45–54、55–64、65 歲及以上）的人數與百分比。家庭住戶統計調查覆蓋陸上非住院人口（約佔常住人口"
        " 99%），小區估計有抽樣誤差；灣仔與東區 2016 年起分界不同，跨 2015 年比較須謹慎。數字按發布原樣存儲；"
        "空缺記為 null，從不以 0 代替。",
        used_for=["分區人口年齡中位數（2001–2025）", "分區年齡結構與 65 歲及以上比例",
                  "年齡中位數及長者比例透鏡", "城市介面的年齡指標"],
    )

    def fetch(self, force: bool = False) -> None:
        _fetch_table(self, MEDIAN_TABLE)
        _fetch_table(self, STRUCTURE_TABLE)

    def process(self) -> dict:
        year = hk.STATS_YEAR
        districts: dict[str, dict] = {}
        total: dict = {"median_age": {}, "share": {}, "count": {}}

        # --- 110-06831: median age ---------------------------------------------------------------
        median = _fetch_table(self, MEDIAN_TABLE)
        for row in median["dataSet"]:
            dc = row.get("DC") or ""
            if dc != "" and dc not in hk.DISTRICTS:
                continue
            if row.get("SEX") or row.get("sv") != "MED_AGE_POP":
                continue
            rec = total if dc == "" else districts.setdefault(dc, {"median_age": {}, "share": {}, "count": {}})
            figure = row.get("figure")
            if figure is None or isinstance(figure, str):
                continue
            rec["median_age"][str(int(row["period"]))] = figure

        # --- 110-06811: age structure ------------------------------------------------------------
        structure = _fetch_table(self, STRUCTURE_TABLE)
        for row in structure["dataSet"]:
            dc = row.get("DC") or ""
            if dc != "" and dc not in hk.DISTRICTS:
                continue
            if row.get("SEX"):
                continue
            code = row.get("AGE")
            if code not in BANDS:
                continue
            key = BANDS[code][0]
            rec = total if dc == "" else districts.setdefault(dc, {"median_age": {}, "share": {}, "count": {}})
            period = str(int(row["period"]))
            figure = row.get("figure")
            if figure is None or isinstance(figure, str):
                continue
            if (row.get("svDesc") or "").startswith("Percentage"):
                rec["share"].setdefault(period, {})[key] = figure
            else:  # "No. ('000)"
                rec["count"].setdefault(period, {})[key] = int(round(figure * 1000))

        missing = [c for c in hk.codes() if c not in districts]
        if missing:
            raise ValueError(f"hk_censd_age: table lacks districts {missing}")
        for name, rec in [("total", total), *districts.items()]:
            for key in ("median_age", "share", "count"):
                rec[key] = {p: rec[key][p] for p in sorted(rec[key], key=int)}
            latest = rec["share"].get(str(year), {})
            absent = [k for k in (b[0] for b in BANDS.values()) if k not in latest]
            if absent:
                raise ValueError(f"hk_censd_age: {name} missing {year} age shares for {absent}")
            if not 99.0 <= sum(latest.values()) <= 101.0:
                raise ValueError(f"hk_censd_age: {name} {year} age bands sum to {sum(latest.values())}, expected ~100")
            med = rec["median_age"].get(str(year))
            if not isinstance(med, (int, float)) or not 0 < med < 120:
                raise ValueError(f"hk_censd_age: {name} has no plausible {year} median age")

        print(f"    {len(districts)} districts + total, {year}; "
              f"{len(next(iter(districts.values()))['share'])} years (2001–{year})")
        return {
            "vintage": f"政府統計處統計表 110-06831 及 110-06811（年齡中位數與年齡組別，年度，2001–{year}）",
            "_files": [f"{MEDIAN_TABLE}.json", f"{STRUCTURE_TABLE}.json"],
            "year": year,
            "units": {"median_age": "歲", "share": "在所屬分區中的百分比（%）", "count": "人"},
            "bands": [{"id": key, "name": name_zh} for key, name_zh in BANDS.values()],
            "districts": districts,
            "total": total,
            "notes": {MEDIAN_TABLE: median["header"].get("tablenote") or [],
                      STRUCTURE_TABLE: structure["header"].get("tablenote") or []},
        }
