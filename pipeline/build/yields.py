"""The game-concept → real-data mapping for the five yields, in one place (docs/HK_PLAN.md §5.3).

Helper module (no build()): used by cities.py (cities.json, nation.json) and states.py (states.json). The YIELDS list
is published in nation.json, so the UI and the Almanac describe exactly what was computed.

Hong Kong's official statistics do not publish GDP by district (the Census and Statistics Department's national
accounts are territory-wide), so the yields use the Business Establishments Statistics (C&SD table 215-16002,
persons engaged by industry section × district, annual average of the stats year's monthly figures) — the most
comprehensive official district-level economic indicator, covering all 18 districts:

* Gold 💰 就業 = total persons engaged (all industries, civil service excluded) — the district's economic activity.
* Production ⚙️ 製造建築 = persons engaged in manufacturing (C) + construction sites (F, manual workers only).
* Food 🌾 糧食 = null everywhere: no official district-level primary-industry indicator exists (BESS has no
  agriculture section; the 2021 census folds agriculture into "Others"; AFCD's fisheries statistics are
  territory-wide). Published as null, never 0, with the reason in the description.
* Science 🔬 科研 = null everywhere (no district-level R&D data).
* Culture 🎭 文化 = null everywhere (no district-level culture data).

The one-basis-for-every-unit rule and the ≥ BASIS_SHARE coverage rule are kept from chinaciv: a yield either has
the same basis for every district or is null everywhere.
"""

from __future__ import annotations

BASIS_SHARE = 0.75
YIELD_KEYS = ["food", "production", "gold", "science", "culture"]

# Per yield, in priority order: (unit, BESS industry sections | field name). "Total" is the BESS all-industries row.
BASES: dict[str, list[tuple[str, object]]] = {
    "food": [],
    "production": [("persons", ["C", "F"])],
    "gold": [("persons", "Total")],
    "science": [],
    "culture": [],
}

# Display metadata (labels are Traditional Chinese, the frontend shows them as is).
META = {
    "food": {"icon": "y-food", "emoji": "🌾", "label": "糧食", "color": "#7fbf3f"},
    "production": {"icon": "y-production", "emoji": "⚙️", "label": "製造建築", "color": "#d9823b"},
    "gold": {"icon": "y-gold", "emoji": "💰", "label": "就業", "color": "#f2c94c"},
    "science": {"icon": "y-science", "emoji": "🔬", "label": "科研", "color": "#4fa3e0"},
    "culture": {"icon": "y-culture", "emoji": "🎭", "label": "文化", "color": "#b07ce0"},
}

# What each basis is, in words (Traditional Chinese, for the yield description).
BASIS_TEXT = {
    ("food", "persons"): "",
    ("production", "persons"): "製造業（C）與建築地盤（F，只包括地盤手工工人）從業人數",
    ("gold", "persons"): "從業人數合計（所有行業，公務員除外）",
    ("science", "persons"): "",
    ("culture", "persons"): "",
}

# Why the null yields are null (published in nation.json).
NULL_REASON = {
    "food": "香港的官方統計沒有分區的第一級產業指標：業務機構統計沒有農業組別，2021 年人口普查把農業、漁業歸入「其他」，"
            "漁農自然護理署的漁業統計只按全港發布。",
    "science": "沒有分區的研究與發展統計（政府統計處只發布全港研發開支）。",
    "culture": "沒有分區的文化產業統計。",
}


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def basis_name(basis) -> str | None:
    """A short machine name of a basis: 'employment:Total', 'employment:C+F', … or None."""
    if basis is None:
        return None
    unit, what = basis
    if unit == "persons":
        return "employment:" + ("+".join(what) if isinstance(what, list) else str(what))
    return str(what)


def basis_value(basis, jobs: dict | None):
    """The value of one yield basis for a district's BESS record (jobs = {section: persons} | None); None when
    unknown. Employment sums need every listed section known (a missing section means null, never 0)."""
    if basis is None:
        return None
    unit, what = basis
    if unit != "persons":
        return None
    if what == "Total":
        v = (jobs or {}).get("Total")
        return v if _is_num(v) else None
    vals = [(jobs or {}).get(k) for k in what]
    return sum(vals) if vals and all(_is_num(v) for v in vals) else None


def coverage(bess: dict, banner_ids: list[str]) -> dict[str, list[tuple[tuple, int]]]:
    """yield key → [(basis, number of banner districts with a value)] for every basis in priority order."""
    out = {}
    for key, options in BASES.items():
        out[key] = [(b, sum(1 for cid in banner_ids
                            if basis_value(b, (bess.get("districts") or {}).get(cid, {}).get("by_industry")) is not None))
                    for b in options]
    return out


def choose_bases(bess: dict, banner_ids: list[str]) -> dict[str, tuple | None]:
    """Per yield, the first basis with data for ≥ BASIS_SHARE of banner districts, else None."""
    cov = coverage(bess, banner_ids)
    n = len(banner_ids)
    out = {}
    for key, rows in cov.items():
        chosen = None
        for basis, have in rows:
            if n and have / n >= BASIS_SHARE:
                chosen = basis
                break
        out[key] = chosen
    return out


def _pct(have: int, n: int) -> str:
    return f"{have}/{n}（{have / n:.0%}）" if n else "0"


def yield_defs(bess: dict, banner_ids: list[str], bases: dict | None = None) -> list[dict]:
    """The nation.json YIELDS list for the chosen bases: {key, icon, emoji, label, color, unit, industries, basis,
    coverage, description}. `unit` is the chosen basis' unit (the priority-1 unit when the yield is null)."""
    bases = bases if bases is not None else choose_bases(bess, banner_ids)
    cov = coverage(bess, banner_ids)
    n = len(banner_ids)
    year = bess.get("year")
    basis_label = bess.get("basis") or "從業人數"
    out = []
    for key in YIELD_KEYS:
        basis = bases.get(key)
        have = dict((basis_name(b), h) for b, h in cov[key])
        tried = "；".join(f"{BASIS_TEXT[(key, b[0])]}僅 {_pct(h, n)} 個區有數據" for b, h in cov[key] if b != basis)
        if basis is None:
            desc = (f"{META[key]['label']}暫缺（全部置空，非 0）：{NULL_REASON.get(key, '')}"
                    f"按規則，每項產出須對所有區使用同一口徑，且該口徑須覆蓋至少 {BASIS_SHARE:.0%} 的區。"
                    + (f"未採用：{tried}。" if tried else ""))
        else:
            desc = (f"{META[key]['label']} = {BASIS_TEXT[(key, basis[0])]}（{basis_label}，{year} 年，"
                    f"政府統計處統計表 215-16002「業務機構統計」，公務員除外）。"
                    f"有數據的區 {_pct(have[basis_name(basis)], n)}。"
                    + ("香港的官方統計沒有分區 GDP，故此項以就業人數為經濟活動指標。" if key == "gold" else ""))
        unit, what = basis if basis is not None else (("persons", []) if not BASES[key] else BASES[key][0])
        if not BASES[key]:
            unit = "persons"
        out.append({
            "key": key,
            **META[key],
            "unit": unit,
            "industries": list(what) if isinstance(what, list) else ([] if what == "Total" else [what]),
            "basis": basis_name(basis),
            "coverage": round(have[basis_name(basis)] / n, 3) if basis is not None and n else None,
            "description": desc,
        })
    return out


def yields_of(bases: dict, jobs: dict | None) -> dict:
    """{yield key: value | None} for one district's BESS by-industry record."""
    return {k: basis_value(bases.get(k), jobs) for k in YIELD_KEYS}