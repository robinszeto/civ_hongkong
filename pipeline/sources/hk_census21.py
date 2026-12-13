"""2021 Population Census — District Council district profiles (C&SD).

The Census and Statistics Department publishes the summary results of the 2021 Population Census for each
District Council district as one bilingual CSV:

    https://www.census2021.gov.hk/doc/DC_21C.zip  →  DC_21C.CSV

The file has four header rows (Traditional Chinese group, English group, Traditional Chinese detail, English
detail), then a machine-readable code row (dc_class, dc, dc_eng, dc_chi, t_pop, …, 209 columns), then 18
district rows (first column = the official district letter), then a land-total row (Z / 陸上總計), then footnotes.

Indicators kept (all as published): total population, sex, sex ratio, five age groups, median age, place of
birth, ethnicity, educational attainment (8 levels), labour force and participation rate, working population,
employment status, non-working population, place of work (works-in-same-district), main employment income
(distribution + medians), occupation (9) and industry (11) of the working population, domestic households
(size, composition, income distribution + median), housing type, tenure, rooms, rent distribution + median,
mortgage, floor area, internal migration. Industry follows the census's own classification, in which
agriculture, fishing and mining are inside "Others" (there is no separate primary-industry column) — the same
coverage gap the Business Establishments Statistics has.

The 2026 census was still being enumerated when this pipeline was built, so 2021 is the latest completed
census; the app's "census year" is 2021 throughout (docs/HK_PLAN.md §4).
"""

from __future__ import annotations

import csv
import re

from ..core import hk
from ..core.source import Source, SourceInfo

URL = "https://www.census2021.gov.hk/doc/DC_21C.zip"
FILE = "DC_21C.CSV"

# Indicator codes kept per district (the code row of the CSV maps them to labels).
KEEP = [
    "t_pop", "pop_m", "pop_f", "sr",
    "age_1", "age_2", "age_3", "age_4", "age_5",
    "t_ma", "ma_m", "ma_f",
    "born_hk", "born_chi", "born_else",
    "ethn_chi", "ethn_phi", "ethn_ind", "ethn_wh", "ethn_oth",
    "edu_prepri", "edu_pri", "edu_lsed", "edu_usec", "edu_dip", "edu_sub", "edu_deg",
    "t_lf", "lfpr_t", "lfpr_m", "lfpr_f", "t_wp",
    "wp_ee", "wp_er", "wp_se", "wp_fw",
    "nwp_hm", "nwp_st", "nwp_re", "nwp_care", "nwp_oth",
    "plw_same", "plw_diff_hk", "plw_diff_kln", "plw_diff_nt", "plw_diff_oth", "plw_hm", "plw_out",
    "t_mmearn", "mmearn_m", "mmearn_f", "t_mmearn_xfdh",
    "wp_a", "wp_b", "wp_c", "wp_d", "wp_e", "wp_f", "wp_g", "wp_h", "wp_i",
    "wp_j", "wp_k", "wp_l", "wp_m", "wp_n", "wp_o", "wp_p", "wp_q", "wp_r", "wp_s", "wp_t",
    "dh", "dhz_1", "dhz_2", "dhz_3", "dhz_4", "dhz_5", "dhz_6", "adhz",
    "ma_hh", "dhi_e1", "dhi_e2", "dhi_e3", "dhi_e4", "dhi_e5", "dhi_e6", "dhi_e7",
    "oq_pub", "oq_s", "oq_pri", "oq_non", "oq_tem",
    "dh_pub", "dh_s", "dh_pri", "dh_non", "dh_tem",
    "dh_r0", "dh_ocm", "dh_ocwm", "dh_st", "dh_co", "dh_rf", "dh_emp",
    "dm_r", "dmr_ir", "fa_m", "dhm_loan",
]


def _num(v):
    s = (v or "").strip().replace(",", "")
    if not s or s in ("-", "…", "*"):
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f == int(f) and abs(f) < 1e15 else f


class HkCensus21(Source):
    info = SourceInfo(
        id="hk_census21",
        title="2021 年人口普查——區議會分區數據（政府統計處）",
        publisher="香港特別行政區政府政府統計處（Census and Statistics Department）",
        homepage="https://www.census2021.gov.hk/",
        license="香港特別行政區政府統計處開放數據",
        description="2021 年人口普查各區議會分區摘要結果（DC_21C.CSV，約 200 項指標／區）：人口、性別、年齡組別、年齡中數數、"
        "出生地點、種族、教育程度、勞動人口與參與率、就業身分、工作地點（同區就業）、就業收入分布與中數數、職業與行業、"
        "家庭住戶（人數、結構、收入中數數）、房屋類型、業權、租金中數數、樓面面積、內部遷移等。"
        "行業分類中農業、漁業歸於「其他」，沒有單獨的第一級產業列。2026 年人口普查仍在進行中，故最新完整人口普查為 2021 年。",
        used_for=["分區人口普查檔案（城市面板）", "2021 年分區人口（七普對照）", "收入／房屋／教育指標"],
    )

    def fetch(self, force: bool = False) -> None:
        # The zip holds a single CSV; download the zip and unzip it into the raw folder.
        import io
        import zipfile
        path = self.download(URL, "DC_21C.zip", force=force, expect_binary=True)
        out = self.raw_dir / FILE
        if force or not out.exists():
            with zipfile.ZipFile(path) as z:
                out.write_bytes(z.read("DC_21C.CSV"))

    def process(self) -> dict:
        with open(self.raw_dir / FILE, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        codes = next(r for r in rows[:8] if r and r[0] == "dc_class")
        # English detail labels (row 3 of the file) for the kept codes, so the UI can show official names.
        en_labels = rows[3]
        tc_labels = rows[2]
        idx = {c: codes.index(c) for c in KEEP if c in codes}
        missing = [c for c in KEEP if c not in idx]
        if missing:
            raise ValueError(f"hk_census21: CSV lacks columns {missing}")
        labels = {c: (en_labels[idx[c]] if idx[c] < len(en_labels) else c) for c in idx}
        labels_tc = {c: (tc_labels[idx[c]] if idx[c] < len(tc_labels) else c) for c in idx}

        districts, total = {}, None
        for r in rows:
            if not r or len(r) < 5:
                continue
            dc = r[0].strip()
            if not re.fullmatch(r"[A-Z]", dc):
                continue
            rec = {"name_eng": r[2].strip(), "name_chi_census": r[3].strip(),
                   "indicators": {c: _num(r[i]) if i < len(r) else None for c, i in idx.items()}}
            if dc == "Z":
                total = rec
            elif dc in hk.DISTRICTS:
                districts[dc] = rec
        if sorted(districts) != hk.codes() or total is None:
            raise ValueError("hk_census21: expected 18 district rows and the land-total row")
        s = sum(districts[c]["indicators"]["t_pop"] or 0 for c in districts)
        t = total["indicators"]["t_pop"]
        if t and abs(s - t) / t > 0.001:
            print(f"      note: district population sum {s} vs land total {t}")
        print(f"    2021 census: {len(districts)} districts, {len(idx)} indicators each; land total {t}")
        return {
            "vintage": "2021 年人口普查——區議會分區摘要結果（政府統計處）",
            "_files": ["DC_21C.zip"],  # the manifest records the downloaded zip; the CSV is extracted from it
            "year": 2021,
            "districts": districts,
            "total": total,
            "labels": labels,
            "labels_tc": labels_tc,
        }