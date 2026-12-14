"""C&SD median monthly household income by district: annual series (table 130-06806).

Census and Statistics Department (C&SD), same open JSON API as the other district tables:

    https://www.censtatd.gov.hk/api/get.php?id=130-06806&lang=en&full_series=1

**130-06806** "Average household size and median monthly household income of households by District Council
district" — annual, 2001–2025, compiled from the General Household Survey (January–December) and the mid-year
population estimates. This pipeline keeps the **median monthly household income** (MED_DH_INC, HK$) for every
district and the territory total; average household size is not used by the map.

Monthly household income is the total cash income of all household members in the month before enumeration:
earnings from all jobs (before MPF deduction) plus rent, interest, dividends, regular pensions/annuity
benefits, regular contributions from persons outside the household and charities, and all government
subsidies. Medians are rounded to the nearest HK$100. The GHS covers the land-based non-institutional
population (~99% of residents), so institutions and people living on board vessels are excluded; district
estimates carry sampling error, and the Wan Chai / Eastern boundaries changed in 2016.
"""

from __future__ import annotations

import json

from ..core import hk
from ..core.source import Source, SourceInfo

API = "https://www.censtatd.gov.hk/api/get.php"
TABLE = "130-06806"
MEASURE = "MED_DH_INC"  # median monthly household income (HK$)


def _fetch_table(source: Source) -> dict:
    url = f"{API}?id={TABLE}&lang=en&full_series=1"
    path = source.download(url, f"{TABLE}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class HkCensdIncome(Source):
    info = SourceInfo(
        id="hk_censd_income",
        title="政府統計處分區住戶收入統計表（130-06806）",
        publisher="香港特別行政區政府政府統計處（Census and Statistics Department）",
        homepage="https://www.censtatd.gov.hk/",
        license="香港特別行政區政府統計處開放數據（無須登記、無須 API 金鑰）",
        description="政府統計處統計表 130-06806「按區議會分區劃分的平均住戶人數及住戶每月收入中位數」的開放 JSON 介面。"
        "每年（2001–2025）按 18 個區議會分區（及全港合計）列出住戶每月收入中位數（港元）；本管線只取此項，"
        "平均住戶人數不納入地圖。收入指住戶所有成員在統計前一個月的現金收入總額（工作收入、租金、利息、"
        "股息、退休金、外界定期供款、慈善捐款及政府資助），中位數四捨五入至最接近一百元。"
        "數據按發布原樣存儲；空缺記為 null，從不以 0 代替。家庭住戶統計調查覆蓋陸上非住院人口（約佔常住人口 99%），"
        "小區估計有抽樣誤差；灣仔與東區 2016 年起分界不同，跨 2015 年比較須謹慎。",
        used_for=["分區住戶收入中位數（2001–2025）", "住戶收入中位數透鏡", "城市介面的收入指標"],
    )

    def fetch(self, force: bool = False) -> None:
        _fetch_table(self)

    def process(self) -> dict:
        table = _fetch_table(self)
        year = hk.STATS_YEAR
        districts: dict[str, dict] = {}
        total: dict = {"median_household_income": {}}

        for row in table["dataSet"]:
            dc = row.get("DC") or ""
            if dc != "" and dc not in hk.DISTRICTS:
                continue
            if row.get("sv") != MEASURE:
                continue
            rec = total if dc == "" else districts.setdefault(dc, {"median_household_income": {}})
            figure = row.get("figure")
            if figure is None or isinstance(figure, str):
                continue
            rec["median_household_income"][str(int(row["period"]))] = figure

        missing = [c for c in hk.codes() if c not in districts]
        if missing:
            raise ValueError(f"hk_censd_income: table lacks districts {missing}")
        for name, rec in [("total", total), *districts.items()]:
            series = rec["median_household_income"]
            rec["median_household_income"] = {p: series[p] for p in sorted(series, key=int)}
            latest = rec["median_household_income"].get(str(year))
            if not isinstance(latest, (int, float)) or latest <= 0:
                raise ValueError(f"hk_censd_income: {name} has no positive {year} median household income")

        print(f"    {len(districts)} districts + total, {year}; "
              f"{len(next(iter(districts.values()))['median_household_income'])} years (2001–{year})")
        return {
            "vintage": f"政府統計處統計表 130-06806（住戶收入中位數，年度，2001–{year}；最新 {year} 年）",
            "_files": [f"{TABLE}.json"],
            "year": year,
            "units": {"median_household_income": "港元（每月）"},
            "districts": districts,
            "total": total,
            "notes": table["header"].get("tablenote") or [],
        }
