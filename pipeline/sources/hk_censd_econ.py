"""C&SD economic statistics: Business Establishments Statistics by district + territory GDP.

Tables used (official, open JSON via the C&SD API, no key):

* **215-16002** 按行業主類、區議會分區及從業人士性別劃分的機構單數數目及從業人數（公務員除外） — the Business
  Establishments Statistics (BESS), monthly 201003–202606. Dimensions: IND (industry section code, e.g. ind_C),
  DC (district letter), SEX. We take SEX total, the single-letter sections (ind_B … ind_S, with construction
  sites under ind_SITE = section F) plus Total, and aggregate the 12 monthly figures of the stats year
  (2025) into an annual average per district × section × measure (EST = establishments, PE = persons engaged).
  This is the app's district economic-activity source: HK's official statistics do not publish GDP by
  district, so employment (jobs) is the comprehensive, fully-covered district economic indicator.
  Caveats carried into the data: construction counts only site manual workers (ind_SITE), and agriculture,
  fishing and mining-quarrying-as-primary are outside the survey's coverage (no section A rows exist).
* **310-34102** Gross Domestic Product (GDP) at current prices — annual 2000–2025. CUR = GDP at current
  market prices (the headline figure), BASICGDPP = GDP at basic prices; HK$ million.
* **310-34101** Gross Domestic Product (GDP) by economic activity at current prices — annual 2000–2025,
  value added at basic prices (HK$ million) by activity. The three-industry split used here:
  primary = "Agriculture, fishing, mining and quarrying"; secondary = Manufacturing + Construction +
  "Electricity, gas and water supply, and waste management"; tertiary = "Services". The split is verified
  against the Total row (must agree within 2%).

Fetched in Traditional Chinese for BESS (official section labels), English for the GDP tables (activity
matching). Figures stored as published; money in HK$ (the source table is HK$ million).
"""

from __future__ import annotations

import json
import re
from collections import defaultdict

from ..core import hk
from ..core.source import Source, SourceInfo

API = "https://www.censtatd.gov.hk/api/get.php"

# BESS single-letter industry sections (code → C&SD Traditional-Chinese label is read from the table itself;
# these are the fallback labels if the label cannot be parsed).
SIMPLE_SECTIONS = {"ind_B": "B", "ind_C": "C", "ind_D": "D", "ind_E": "E", "ind_SITE": "F", "ind_G": "G",
                   "ind_H": "H", "ind_I": "I", "ind_J": "J", "ind_K": "K", "ind_L": "L", "ind_M": "M",
                   "ind_N": "N", "ind_P": "P", "ind_Q": "Q", "ind_R": "R", "ind_S": "S"}

# GDP by economic activity: the aggregate rows used for the three-industry split.
GDP_PRIMARY = "Agriculture, fishing, mining and quarrying"
GDP_SECONDARY = ("Manufacturing", "Construction", "Electricity, gas and water supply, and waste management")
GDP_TERTIARY = "Services"
GDP_AGGREGATES = (GDP_PRIMARY, *GDP_SECONDARY, GDP_TERTIARY, "Total")


def _fetch(source: Source, tid: str, lang: str) -> dict:
    url = f"{API}?id={tid}&lang={lang}&full_series=1"
    path = source.download(url, f"{tid}_{lang}.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class HkCensdEcon(Source):
    info = SourceInfo(
        id="hk_censd_econ",
        title="政府統計處經濟統計表（215-16002 業務機構統計；310-34102／310-34101 本地生產總值）",
        publisher="香港特別行政區政府政府統計處（Census and Statistics Department）",
        homepage="https://www.censtatd.gov.hk/",
        license="香港特別行政區政府統計處開放數據（無須登記、無須 API 金鑰）",
        description="215-16002「業務機構統計」：按行業主類與區議會分區的機構單數數目及從業人數（公務員除外），月度數據，"
        "本管線取統計年（2025 年）1–12 月的年平均。建築地盤只包括地盤手工工人；農業、漁業不在調查範圍。"
        "310-34102：按當期市場價格計算的本地生產總值（年度，2000–2025，百萬港元）。310-34101：按經濟活動劃分的本地生產總值"
        "（基本價格增加值），用於第一／第二／第三次產業劃分（與總值核對，誤差須小於 2%）。"
        "香港的官方統計沒有分區 GDP，因此分區經濟指標以就業人數（從業人數）為準。",
        used_for=["分區就業（金幣產出）", "分區建築＋製造業就業（生產力產出）", "分區行業就業結構", "全港 GDP 與三次產業"],
    )

    def fetch(self, force: bool = False) -> None:
        _fetch(self, "215-16002", "tc")
        _fetch(self, "310-34102", "en")
        _fetch(self, "310-34101", "en")

    # --- BESS ---------------------------------------------------------------------------------

    def _bess(self, year: int) -> dict:
        t = _fetch(self, "215-16002", "tc")
        months = {f"{year}{m:02d}" for m in range(1, 13)}
        sections: dict[str, str] = {}
        sums: dict[tuple, list] = defaultdict(list)
        for row in t["dataSet"]:
            if row.get("SEX") not in ("", None) or row.get("period") not in months:
                continue
            dc = row.get("DC") or ""
            if dc != "" and dc not in hk.DISTRICTS:
                continue
            ind = row.get("IND") or ""
            if ind == "":
                sec = "Total"
            elif ind in SIMPLE_SECTIONS:
                sec = SIMPLE_SECTIONS[ind]
            else:
                continue  # composites (B、D 及 E …), subsets (G45-46, G47) — would double-count
            if sec != "Total" and "," in (row.get("INDDesc") or ""):
                continue
            m = re.match(r"^([A-Z])\s*[:：]", row.get("INDDesc") or "")
            if sec != "Total":
                sections[sec] = (row.get("INDDesc") or "").split(":", 1)[-1].split("：", 1)[-1].strip() or sections.get(sec, sec)
            fig = row["figure"]
            if fig is None or isinstance(fig, str):
                continue  # a null/suppressed month must not poison the annual mean (or crash it)
            sums[(dc, sec, row["sv"])].append(fig)
        def agg(dc: str) -> dict:
            out = {"establishments": None, "engaged": None, "by_industry": {}}
            for sec in sorted(sections) + ["Total"]:
                pe = sums.get((dc, sec, "PE"))
                if pe:
                    out["by_industry"][sec] = int(round(sum(pe) / len(pe)))
            est = sums.get((dc, "Total", "EST"))
            pe = sums.get((dc, "Total", "PE"))
            out["establishments"] = int(round(sum(est) / len(est))) if est else None
            out["engaged"] = int(round(sum(pe) / len(pe))) if pe else None
            return out
        districts = {c: agg(c) for c in hk.codes()}
        total = agg("")
        if all(d["engaged"] is None for d in districts.values()) and total["engaged"] is None:
            raise ValueError("hk_censd_econ: 215-16002 parsed no engaged figures at all (table layout changed?)")
        # sanity: sections should roughly sum to the total
        for name, rec in (("total", total), *districts.items()):
            s = sum(v for k, v in rec["by_industry"].items() if k != "Total")
            if rec["engaged"] and s:
                share = s / rec["engaged"]
                if not 0.9 <= share <= 1.05:
                    print(f"      note: {name} section sum {s} vs engaged {rec['engaged']} ({share:.2f})")
        return {
            "year": year,
            "basis": f"{year} 年 1–12 月月度數字的年平均（機構單數數目及從業人數，公務員除外）",
            "sections": {"Total": "總計", **{k: sections.get(k, k) for k in sorted(sections)}},
            "districts": districts,
            "total": total,
            "note": "建築地盤（F）只包括地盤手工工人；農業、漁業及採礦採石以外的第一級活動不在調查範圍內（無 A 組）。"
            "空缺記為 null，從不以 0 代替。",
        }

    # --- GDP ----------------------------------------------------------------------------------

    def _gdp(self, year: int) -> dict:
        t2 = _fetch(self, "310-34102", "en")
        market: dict[str, int] = {}
        basic: dict[str, int] = {}
        for row in t2["dataSet"]:
            fig = row["figure"]
            if fig is None or isinstance(fig, str):
                continue
            if row["sv"] == "CUR":
                market[row["period"]] = int(fig)
            elif row["sv"] == "BASICGDPP":
                basic[row["period"]] = int(fig)
        t3 = _fetch(self, "310-34101", "en")
        act: dict[str, dict[str, int]] = defaultdict(dict)  # activity → period → HK$ million
        for row in t3["dataSet"]:
            if row.get("svDesc") != "HK$ million":
                continue
            a = (row.get("ACTIVITYDesc") or "").strip()
            if a in GDP_AGGREGATES:
                fig = row["figure"]
                if fig is None or isinstance(fig, str):
                    continue
                act[a][row["period"]] = int(fig)
        for a in GDP_AGGREGATES:
            if str(year) not in act[a]:
                raise ValueError(f"hk_censd_econ: 310-34101 has no {year} figure for {a!r}")
        if str(year) not in market:
            raise ValueError(f"hk_censd_econ: 310-34102 has no {year} market-price (CUR) figure")
        prim = act[GDP_PRIMARY][str(year)]
        sec = sum(act[a][str(year)] for a in GDP_SECONDARY)
        ter = act[GDP_TERTIARY][str(year)]
        tot = act["Total"][str(year)]
        err = abs(prim + sec + ter - tot) / tot
        if err > 0.02:
            raise ValueError(f"hk_censd_econ: three-industry split disagrees with Total by {err:.1%}")
        # full series for the split (per year, basic prices)
        ser = {"primary": {}, "secondary": {}, "tertiary": {}, "Total": {}}
        for p in sorted(act["Total"]):
            if p in act[GDP_PRIMARY] and all(p in act[a] for a in GDP_SECONDARY) and p in act[GDP_TERTIARY]:
                ser["primary"][p] = act[GDP_PRIMARY][p]
                ser["secondary"][p] = sum(act[a][p] for a in GDP_SECONDARY)
                ser["tertiary"][p] = act[GDP_TERTIARY][p]
                ser["Total"][p] = act["Total"][p]
        print(f"      GDP {year}: market HK${market[str(year)]/1e6:.3f} trillion; split err {err:.2%}")
        return {
            "year": year,
            "currency": "HKD",
            "unit": "百萬港元（表內原單數）",
            "market_prices_m": {k: v for k, v in sorted(market.items())},
            "basic_prices_m": {k: v for k, v in sorted(basic.items())},
            "by_activity_m": {"Total": tot, "primary": prim, "secondary": sec, "tertiary": ter},
            "by_activity_series_m": {k: {kk: v for kk, v in sorted(vv.items())} for k, vv in ser.items()},
            "activity_rows": {"primary": GDP_PRIMARY, "secondary": list(GDP_SECONDARY), "tertiary": GDP_TERTIARY},
            "note": "headline GDP 為按當期市場價格 計算（310-34102 CUR）；三次產業 劃分按經濟活動的基本價格 增加值"
            "（310-34101），兩者口徑略有分別（基本價格 + 產品稅 + 統計遺失 = 支出法 GDP）。",
        }

    def process(self) -> dict:
        year = hk.STATS_YEAR
        return {
            "vintage": f"政府統計處統計表 215-16002（{year} 年月度年平均）；310-34102／310-34101（{year} 年）",
            "_files": ["215-16002_tc.json", "310-34102_en.json", "310-34101_en.json"],
            "year": year,
            "bess": self._bess(year),
            "gdp": self._gdp(year),
        }