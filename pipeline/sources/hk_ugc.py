"""UGC-funded institutions (universities) with official coordinates, from the University Grants Committee.

The UGC publishes its list of UGC-funded institutions as an open CSV with addresses and coordinates
(Traditional Chinese edition used here):

    https://www.ugcs.gov.hk/datagovhk/UGC-Funded-Institutions_TC.csv

Columns: facility name, address, website, northing, easting (HK1980 grid), latitude, longitude. The eight
institutions are the map's "university" wonders (docs/HK_PLAN.md §5); coordinates are as published (HK1980
grid / WGS-84 latitude-longitude — at a 500 m hex grid the datum difference is negligible).
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo

URL = "https://www.ugcs.gov.hk/datagovhk/UGC-Funded-Institutions_TC.csv"
FILE = "UGC-Funded-Institutions_TC.csv"


class HkUgc(Source):
    info = SourceInfo(
        id="hk_ugc",
        title="教資會資助院校（大學院委員會／大學教育資助委員會）地點數據",
        publisher="香港特別行政區政府大學教育資助委員會（University Grants Committee）",
        homepage="https://www.ugcs.gov.hk/",
        license="香港特別行政區政府開放數據",
        description="教資會公布的八所資助院校（大學及專上學院）一覽：英文名稱、地址、網站、座標（北線／東線座標及經緯度）。"
        "座標為檔案原發布座標，未作轉換。",
        used_for=["奇觀：大專院校"],
    )

    def fetch(self, force: bool = False) -> None:
        self.download(URL, FILE, force=force)

    def process(self) -> dict:
        raw = (self.raw_dir / FILE).read_bytes()
        text = None
        for enc in ("utf-8-sig", "cp950", "big5", "big5.hkscc"):
            try:
                text = raw.decode(enc)
                break
            except (UnicodeDecodeError, LookupError):
                continue
        if text is None:
            raise ValueError("hk_ugc: cannot decode the CSV (tried utf-8, cp950, big5)")
        import csv as _csv
        import io
        reader = _csv.DictReader(io.StringIO(text))
        cols = reader.fieldnames or []
        if not cols:
            raise ValueError("hk_ugc: empty CSV")

        def find(*needles):
            for c in cols:
                cl = str(c).lower()
                if any(n.lower() in cl for n in needles):
                    return c
            return None

        c_name = find("facility name", "設施名稱", "院校名稱", "name") or cols[0]
        c_addr = find("address", "地址")
        c_web = find("website", "網站")
        c_lat = find("latitude", "緯度")
        c_lon = find("longitude", "經度")
        if not (c_lat and c_lon):
            raise ValueError(f"hk_ugc: no latitude/longitude columns in {cols}")
        institutions = []
        for r in reader:
            name = (r.get(c_name) or "").strip()
            lat = (r.get(c_lat) or "").strip()
            lon = (r.get(c_lon) or "").strip()
            if not name or not lat or not lon:
                continue
            try:
                lat_f, lon_f = float(lat), float(lon)
            except ValueError:
                continue
            institutions.append({
                "name": name,
                "address": (r.get(c_addr) or "").strip() if c_addr else "",
                "website": (r.get(c_web) or "").strip() if c_web else "",
                "lat": round(lat_f, 5),
                "lon": round(lon_f, 5),
            })
        if len(institutions) < 8:
            raise ValueError(f"hk_ugc: expected 8 institutions, got {len(institutions)}")
        print(f"    {len(institutions)} UGC-funded institutions")
        return {
            "vintage": "大學教育資助委員會「教資會資助院校」開放數據檔案（下載日期見 manifest）",
            "_files": [FILE],
            "institutions": institutions,
        }