"""C&SD educational attainment by district: the whole 2001–2025 series (table 110-06812).

Census and Statistics Department (C&SD) publishes the table as open JSON through the same stable API used by
hk_censd_pop:

    https://www.censtatd.gov.hk/api/get.php?id=110-06812&lang=en&full_series=1

**110-06812** "Land-based non-institutional population aged 15 and over by District Council district, sex and
educational attainment" — annual, compiled from the General Household Survey (January–December) and the
mid-year population estimates. Dimensions: DC (18 district letters + "" Total), SEX (Total/Male/Female), EDU
(7 published levels) and two measures: number of persons in thousands and percentage share in the respective
sex and district. This pipeline keeps the Total sex (the app's lens and district profile compare districts as
a whole; the sex breakdown stays available in the published table).

The seven published levels are kept as published, including the "post-secondary" total *and* its two
sub-components (non-degree / degree), so a stacked profile uses five non-overlapping bands while the lens can
read the degree share directly:

    GHS_1    Primary and below
    GHS_2.1  Lower secondary
    GHS_2.2  Upper secondary
    GHS_3    Post-secondary
    GHS_3.1  Post-secondary: non-degree
    GHS_3.2  Post-secondary: degree

Caveats carried from the table: the GHS covers the land-based non-institutional population (~99% of the
resident population) and excludes inmates of institutions and people living on board vessels; counts are
rounded to the nearest hundred; small district estimates carry relatively large sampling error; and the Wan
Chai / Eastern boundaries changed in 2016, so those two districts are not strictly comparable across 2015.
"""

from __future__ import annotations

import json

from ..core import hk
from ..core.source import Source, SourceInfo

API = "https://www.censtatd.gov.hk/api/get.php"
TABLE = "110-06812"

# Published EDU code → (interim key, Traditional Chinese name, English name).
LEVELS = {
    "GHS_1": ("primary_below", "小學及以下", "Primary and below"),
    "GHS_2.1": ("lower_secondary", "初中", "Lower secondary"),
    "GHS_2.2": ("upper_secondary", "高中", "Upper secondary"),
    "GHS_3": ("post_secondary", "專上教育", "Post-secondary"),
    "GHS_3.1": ("post_secondary_non_degree", "專上教育：非學位", "Post-secondary: non-degree"),
    "GHS_3.2": ("post_secondary_degree", "專上教育：學位", "Post-secondary: degree"),
}

# The five non-overlapping bands that sum to 100% (the post-secondary total is kept too, but not displayed).
DISPLAY_LEVELS = ["primary_below", "lower_secondary", "upper_secondary",
                  "post_secondary_non_degree", "post_secondary_degree"]


def _fetch_table(source: Source) -> dict:
    url = f"{API}?id={TABLE}&lang=en&full_series=1"
    path = source.download(url, f"{TABLE}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class HkCensdEdu(Source):
    info = SourceInfo(
        id="hk_censd_edu",
        title="政府統計處分區教育程度統計表（110-06812）",
        publisher="香港特別行政區政府政府統計處（Census and Statistics Department）",
        homepage="https://www.censtatd.gov.hk/",
        license="香港特別行政區政府統計處開放數據（無須登記、無須 API 金鑰）",
        description="政府統計處統計表 110-06812「按區議會分區、性別及教育程度劃分的陸上非住院人口（15 歲及以上）」"
        "的開放 JSON 介面。每年（2001–2025）按 18 個區議會分區（及全港合計）列出七個教育程度：小學及以下、初中、"
        "高中、專上教育（另分非學位與學位），並同時提供人數（千人→人）與在所屬性別及分區中的百分比。"
        "本管線取總計（不分性別）。數據按發布原樣存儲；空缺記為 null，從不以 0 代替。"
        "調查為家庭住戶統計調查，覆蓋陸上非住院人口（約佔常住人口 99%），人數四捨五入至最接近一百；"
        "灣仔與東區 2016 年起的分界與之前不同，跨 2015 年的比較須謹慎。",
        used_for=["分區教育程度（15 歲及以上）", "學位人口比例透鏡", "城市介面的教育程度分布"],
    )

    def fetch(self, force: bool = False) -> None:
        _fetch_table(self)

    def process(self) -> dict:
        table = _fetch_table(self)
        year = hk.STATS_YEAR
        districts: dict[str, dict] = {}
        total: dict = {"count": {}, "share": {}}

        for row in table["dataSet"]:
            dc = row.get("DC") or ""
            if dc != "" and dc not in hk.DISTRICTS:
                continue  # HK / KLN / NT aggregate rows are not districts
            if row.get("SEX"):
                continue  # keep the Total sex only
            code = row.get("EDU")
            if code not in LEVELS:
                continue
            key = LEVELS[code][0]
            rec = total if dc == "" else districts.setdefault(dc, {"count": {}, "share": {}})
            period = str(int(row["period"]))
            figure = row.get("figure")
            if figure is None or isinstance(figure, str):
                continue
            desc = row.get("svDesc") or ""
            if desc.startswith("Percentage"):
                rec["share"].setdefault(period, {})[key] = figure
            else:  # "No. ('000)"
                rec["count"].setdefault(period, {})[key] = int(round(figure * 1000))

        missing = [c for c in hk.codes() if c not in districts]
        if missing:
            raise ValueError(f"hk_censd_edu: table lacks districts {missing}")
        for name, rec in [("total", total), *districts.items()]:
            for measure in ("count", "share"):
                rec[measure] = {p: rec[measure][p] for p in sorted(rec[measure], key=int)}
                latest = rec[measure].get(str(year), {})
                absent = [k for k in LEVELS.values() if k[0] not in latest]
                if absent:
                    raise ValueError(f"hk_censd_edu: {name} missing {year} {measure} for {[a[0] for a in absent]}")
            bands = sum(rec["share"][str(year)][k] for k in
                        ("primary_below", "lower_secondary", "upper_secondary", "post_secondary"))
            if not 99.0 <= bands <= 101.0:
                raise ValueError(f"hk_censd_edu: {name} {year} non-overlapping bands sum to {bands}, expected ~100")

        print(f"    {len(districts)} districts + total, {year}; "
              f"{len(next(iter(districts.values()))['share'])} years (2001–{year})")
        return {
            "vintage": f"政府統計處統計表 110-06812（教育程度，年度，2001–{year}；最新 {year} 年）",
            "_files": [f"{TABLE}.json"],
            "year": year,
            "units": {"count": "人", "share": "在所屬分區中的百分比（%）"},
            "levels": [
                {"id": key, "name": name_zh, "name_en": name_en, "display": key in DISPLAY_LEVELS}
                for code, (key, name_zh, name_en) in LEVELS.items()
            ],
            "districts": districts,
            "total": total,
            "notes": table["header"].get("tablenote") or [],
        }
