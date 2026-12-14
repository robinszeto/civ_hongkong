"""C&SD median age by district: annual series (table 110-06831).

Census and Statistics Department (C&SD), same open JSON API as the other district tables:

    https://www.censtatd.gov.hk/api/get.php?id=110-06831&lang=en&full_series=1

**110-06831** "Median age of land-based non-institutional population and labour force by District Council
district and sex" — annual, 2001–2025, compiled from the General Household Survey and the mid-year population
estimates. This pipeline keeps the **median age of the population** (MED_AGE_POP) for every district and the
territory total, Total sex; the labour-force median and the sex breakdown stay in the published table.

The GHS covers the land-based non-institutional population (~99% of residents), excluding inmates of
institutions and people living on board vessels. District medians carry sampling error; the Wan Chai /
Eastern boundaries changed in 2016, so those two districts are not strictly comparable across 2015.
"""

from __future__ import annotations

import json

from ..core import hk
from ..core.source import Source, SourceInfo

API = "https://www.censtatd.gov.hk/api/get.php"
TABLE = "110-06831"
MEASURE = "MED_AGE_POP"  # median age of the population (years)


def _fetch_table(source: Source) -> dict:
    url = f"{API}?id={TABLE}&lang=en&full_series=1"
    path = source.download(url, f"{TABLE}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class HkCensdAge(Source):
    info = SourceInfo(
        id="hk_censd_age",
        title="政府統計處分區年齡中位數統計表（110-06831）",
        publisher="香港特別行政區政府政府統計處（Census and Statistics Department）",
        homepage="https://www.censtatd.gov.hk/",
        license="香港特別行政區政府統計處開放數據（無須登記、無須 API 金鑰）",
        description="政府統計處統計表 110-06831「按區議會分區及性別劃分的陸上非住院人口與勞動人口年齡中位數」"
        "的開放 JSON 介面。每年（2001–2025）按 18 個區議會分區（及全港合計）列出人口年齡中位數（歲）；"
        "本管線取總計（不分性別）的人口年齡中位數，勞動人口年齡中位數不納入地圖。"
        "家庭住戶統計調查覆蓋陸上非住院人口（約佔常住人口 99%），小區估計有抽樣誤差；"
        "灣仔與東區 2016 年起分界不同，跨 2015 年比較須謹慎。數字按發布原樣存儲；空缺記為 null，從不以 0 代替。",
        used_for=["分區人口年齡中位數（2001–2025）", "年齡中位數透鏡", "城市介面的年齡指標"],
    )

    def fetch(self, force: bool = False) -> None:
        _fetch_table(self)

    def process(self) -> dict:
        table = _fetch_table(self)
        year = hk.STATS_YEAR
        districts: dict[str, dict] = {}
        total: dict = {"median_age": {}}

        for row in table["dataSet"]:
            dc = row.get("DC") or ""
            if dc != "" and dc not in hk.DISTRICTS:
                continue
            if row.get("SEX"):
                continue  # keep the Total sex only
            if row.get("sv") != MEASURE:
                continue
            rec = total if dc == "" else districts.setdefault(dc, {"median_age": {}})
            figure = row.get("figure")
            if figure is None or isinstance(figure, str):
                continue
            rec["median_age"][str(int(row["period"]))] = figure

        missing = [c for c in hk.codes() if c not in districts]
        if missing:
            raise ValueError(f"hk_censd_age: table lacks districts {missing}")
        for name, rec in [("total", total), *districts.items()]:
            series = rec["median_age"]
            rec["median_age"] = {p: series[p] for p in sorted(series, key=int)}
            latest = rec["median_age"].get(str(year))
            if not isinstance(latest, (int, float)) or not 0 < latest < 120:
                raise ValueError(f"hk_censd_age: {name} has no plausible {year} median age")

        print(f"    {len(districts)} districts + total, {year}; "
              f"{len(next(iter(districts.values()))['median_age'])} years (2001–{year})")
        return {
            "vintage": f"政府統計處統計表 110-06831（年齡中位數，年度，2001–{year}；最新 {year} 年）",
            "_files": [f"{TABLE}.json"],
            "year": year,
            "units": {"median_age": "歲"},
            "districts": districts,
            "total": total,
            "notes": table["header"].get("tablenote") or [],
        }
