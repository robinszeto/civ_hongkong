"""Country park and marine park statistics from the Agriculture, Fisheries and Conservation Department (AFCD).

AFCD publishes the annual country-park statistics as an open CSV (Traditional Chinese edition used here):

    https://www.afcd.gov.hk/data/countrypark_statistic_tc.csv

Columns (territory-wide, one row per year): year, litter collected (metric tonnes), hill fires inside or
threatening country parks (number), visitors (millions), participants in educational services, trees planted
inside country parks. This is territory-level context for the Almanac (the per-park boundaries come from
hk_osm); it is the official AFCD series, not a modelled estimate.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo

URL = "https://www.afcd.gov.hk/data/countrypark_statistic_tc.csv"
FILE = "countrypark_statistic_tc.csv"


class HkAfcd(Source):
    info = SourceInfo(
        id="hk_afcd",
        title="郊野公園及海岸公園統計（漁農自然護理署）",
        publisher="香港特別行政區政府漁農自然護理署（Agriculture, Fisheries and Conservation Department）",
        homepage="https://www.afcd.gov.hk/",
        license="香港特別行政區政府開放數據",
        description="漁農自然護理署公布的郊野公園年度統計（全港合計，每年一列）：收集垃圾（公噸）、郊野公園內或威脅郊野公園的山火"
        "（宗數）、郊野公園遊客人次（百萬）、教育服務參加者、植樹數量。用於百科的郊野公園背景數字；各郊野公園的邊界來自 "
        "hk_osm（OpenStreetMap，附漁護署運營者標注）。",
        used_for=["百科：郊野公園Visitor與山火統計"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force)

    def process(self) -> dict:
        rows = []
        with open(self.raw_dir / FILE, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            cols = reader.fieldnames or []
            for r in reader:
                year = (r.get(cols[0]) or "").strip()
                if not year.isdigit():
                    continue
                rows.append({
                    "year": int(year),
                    "litter_t": r.get(cols[1]),
                    "hill_fires": r.get(cols[2]),
                    "visitors_m": r.get(cols[3]),
                    "education_participants": r.get(cols[4]),
                    "trees_planted": r.get(cols[5]),
                })
        rows.sort(key=lambda x: x["year"])
        if not rows:
            raise ValueError("hk_afcd: no yearly rows in the CSV")
        print(f"    AFCD country-park statistics {rows[0]['year']}–{rows[-1]['year']}")
        return {
            "vintage": f"漁農自然護理署郊野公園統計（{rows[0]['year']}–{rows[-1]['year']} 年）",
            "_files": [FILE],
            "columns": cols,
            "rows": rows,
        }