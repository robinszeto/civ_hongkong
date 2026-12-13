"""Reference tables for Hong Kong: the 18 District Council districts.

District codes are the official one-letter District Council district codes used by the Census and Statistics
Department (C&SD statistical tables, e.g. table 110-02001) — A–T without I and O. The Chinese names are the
official district names (as used by the Home Affairs Department and C&SD); the English names are C&SD's.
Region groups the districts into Hong Kong Island, Kowloon and the New Territories (the census's own grouping).

There is exactly one "country" here: Hong Kong SAR. Its 18 districts are both the map's states (colouring,
labels) and its banner cities — there is no second administrative tier on the map (docs/HK_PLAN.md §3).
"""

from __future__ import annotations

# code → (Chinese name, English name, region)
DISTRICTS: dict[str, tuple[str, str, str]] = {
    "A": ("中西區", "Central and Western", "HK"),
    "B": ("灣仔", "Wan Chai", "HK"),
    "C": ("東區", "Eastern", "HK"),
    "D": ("南區", "Southern", "HK"),
    "E": ("油尖旺", "Yau Tsim Mong", "KLN"),
    "F": ("深水埗", "Sham Shui Po", "KLN"),
    "G": ("九龍城", "Kowloon City", "KLN"),
    "H": ("黃大仙", "Wong Tai Sin", "KLN"),
    "J": ("觀塘", "Kwun Tong", "KLN"),
    "K": ("荃灣", "Tsuen Wan", "NT"),
    "L": ("屯門", "Tuen Mun", "NT"),
    "M": ("元朗", "Yuen Long", "NT"),
    "N": ("北區", "North", "NT"),
    "P": ("大埔", "Tai Po", "NT"),
    "Q": ("西貢", "Sai Kung", "NT"),
    "R": ("沙田", "Sha Tin", "NT"),
    "S": ("葵青", "Kwai Tsing", "NT"),
    "T": ("離島", "Islands", "NT"),
}

REGION_LABEL = {"HK": "香港島", "KLN": "九龍", "NT": "新界"}
REGION_ORDER = ("HK", "KLN", "NT")

KIND = "district"
KIND_LABEL = "區議會分區"
CURRENCY = "HKD"

# The stats year and census year used across the app (docs/HK_PLAN.md §4).
STATS_YEAR = 2025        # mid-year population estimates, C&SD table 110-02001 (latest)
CENSUS_YEAR = 2021       # 2021 Population Census (the 2026 census was still being enumerated)
GROWTH_WINDOW = (2020, STATS_YEAR)  # mid-year population growth window


def codes() -> list[str]:
    """The 18 district codes in official (alphabetical) order."""
    return sorted(DISTRICTS)


def is_district(code: str) -> bool:
    return code in DISTRICTS