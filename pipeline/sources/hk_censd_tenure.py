"""C&SD housing tenure by district: annual series (table 130-06803).

Census and Statistics Department (C&SD), same open JSON API as the other district tables:

    https://www.censtatd.gov.hk/api/get.php?id=130-06803&lang=en&full_series=1

**130-06803** "Domestic households by District Council district and tenure of accommodation" — annual,
2001–2025, compiled from the General Household Survey and the mid-year population estimates. The table
publishes three tenure groups:

* **Owner-occupiers** — the household owns the quarters it lives in.
* **Sole tenants** — the household rents the whole quarters (this includes public rental housing as well as
  private tenancies).
* **Others** — co-tenants, rent-free occupation and other arrangements.

This pipeline keeps counts and percentage shares for all three groups, every district and the territory
total. The GHS covers the land-based non-institutional population (~99% of residents); district estimates
carry sampling error, and the Wan Chai / Eastern boundaries changed in 2016.
"""

from __future__ import annotations

import json

from ..core import hk
from ..core.source import Source, SourceInfo

API = "https://www.censtatd.gov.hk/api/get.php"
TABLE = "130-06803"

# Published TENURE code → (interim key, Traditional Chinese name, English name).
TENURES = {
    "1": ("owner", "自置居所", "Owner-occupiers"),
    "2": ("tenant", "租住", "Sole tenants"),
    "3_4_5": ("other", "其他", "Others"),
}


def _fetch_table(source: Source) -> dict:
    url = f"{API}?id={TABLE}&lang=en&full_series=1"
    path = source.download(url, f"{TABLE}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class HkCensdTenure(Source):
    info = SourceInfo(
        id="hk_censd_tenure",
        title="政府統計處分區住戶居住權統計表（130-06803）",
        publisher="香港特別行政區政府政府統計處（Census and Statistics Department）",
        homepage="https://www.censtatd.gov.hk/",
        license="香港特別行政區政府統計處開放數據（無須登記、無須 API 金鑰）",
        description="政府統計處統計表 130-06803「按區議會分區及居住權劃分的家庭住戶」的開放 JSON 介面。"
        "每年（2001–2025）按 18 個區議會分區（及全港合計）列出三類居住權：自置居所、租住（包括公營租住房屋"
        "及私人租住）與其他（合租、免租等），同時提供住戶數（千人→戶）與在所屬分區中的百分比。"
        "家庭住戶統計調查覆蓋陸上非住院人口（約佔常住人口 99%），小區估計有抽樣誤差；"
        "灣仔與東區 2016 年起分界不同，跨 2015 年比較須謹慎。數字按發布原樣存儲；空缺記為 null，從不以 0 代替。",
        used_for=["分區住戶居住權（2001–2025）", "自置居所住戶比例透鏡", "城市介面的房屋指標"],
    )

    def fetch(self, force: bool = False) -> None:
        _fetch_table(self)

    def process(self) -> dict:
        table = _fetch_table(self)
        year = hk.STATS_YEAR
        districts: dict[str, dict] = {}
        total: dict = {"share": {}, "count": {}}

        for row in table["dataSet"]:
            dc = row.get("DC") or ""
            if dc != "" and dc not in hk.DISTRICTS:
                continue
            code = str(row.get("TENURE") or "")
            if code not in TENURES:
                continue
            key = TENURES[code][0]
            rec = total if dc == "" else districts.setdefault(dc, {"share": {}, "count": {}})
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
            raise ValueError(f"hk_censd_tenure: table lacks districts {missing}")
        for name, rec in [("total", total), *districts.items()]:
            for measure in ("share", "count"):
                rec[measure] = {p: rec[measure][p] for p in sorted(rec[measure], key=int)}
                latest = rec[measure].get(str(year), {})
                absent = [k for k in (t[0] for t in TENURES.values()) if k not in latest]
                if absent:
                    raise ValueError(f"hk_censd_tenure: {name} missing {year} {measure} for {absent}")
            bands = sum(rec["share"][str(year)].values())
            if not 99.0 <= bands <= 101.0:
                raise ValueError(f"hk_censd_tenure: {name} {year} tenure shares sum to {bands}, expected ~100")

        print(f"    {len(districts)} districts + total, {year}; "
              f"{len(next(iter(districts.values()))['share'])} years (2001–{year})")
        return {
            "vintage": f"政府統計處統計表 130-06803（住戶居住權，年度，2001–{year}；最新 {year} 年）",
            "_files": [f"{TABLE}.json"],
            "year": year,
            "units": {"share": "在所屬分區中的百分比（%）", "count": "戶"},
            "tenures": [{"id": key, "name": name_zh, "name_en": name_en}
                        for key, name_zh, name_en in TENURES.values()],
            "districts": districts,
            "total": total,
            "notes": table["header"].get("tablenote") or [],
        }
