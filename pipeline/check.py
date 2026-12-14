"""Validate web/data/*.json against docs/DATA_CONTRACTS.md (HK edition) and print a data-quality report.

Every line is PASS / NOTE / WARN / FAIL; `pipeline check` exits 1 on any FAIL. Builder-specific checks live in
the builder modules (discovered and run at the end, each line prefixed with the module name).
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from .core import hk
from .core.paths import WEB_DATA

WORLD_VERSION = 1
PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]
YIELD_KEYS = ["food", "production", "gold", "science", "culture"]
ECON_FIELDS = ["population", "population_year", "pop_census_2021", "employed", "yields", "jobs", "gdp",
               "gdp_year", "currency", "gdp_by_industry", "growth", "growth_years"]

RESULTS: list[tuple[str, str]] = []


def emit(level: str, msg: str) -> None:
    RESULTS.append((level, msg))


def load(name: str):
    p = WEB_DATA / name
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# ---------------------------------------------------------------- world.json


def check_world(w) -> int:
    """Returns the grid size (or 0 when world.json is missing/invalid)."""
    if w is None:
        emit("FAIL", "world.json missing (run: uv run python -m pipeline build world)")
        return 0
    out = []

    def bail() -> int:
        """Emit what was collected so far and report no grid size."""
        for level, msg in out:
            emit(level, msg)
        return 0

    if w.get("version") != WORLD_VERSION:
        out.append(("FAIL", f"world.json version {w.get('version')!r}, expected {WORLD_VERSION}"))
    grid = w.get("grid") or {}
    cols, rows, radius = grid.get("cols"), grid.get("rows"), grid.get("radius")
    if not (is_num(cols) and is_num(rows) and is_num(radius)):
        out.append(("FAIL", f"world.json grid invalid: {grid}"))
        return bail()
    size = cols * rows
    lengths_ok = True
    for key in ("owner", "elev", "elev_max", "water", "relief", "cover"):
        arr = w.get(key)
        if not isinstance(arr, list) or len(arr) != size:
            out.append(("FAIL", f"world.json {key}: expected {size} values, got {len(arr) if isinstance(arr, list) else '?'}"))
            lengths_ok = False
    if not lengths_ok:
        # Every check below cross-indexes these arrays by cell; mismatched lengths would raise IndexError
        # (or TypeError on a null owner) instead of reporting cleanly, so stop at the length FAIL.
        return bail()
    owner = w.get("owner") or []
    if any(not is_num(v) for v in owner):
        out.append(("FAIL", "world.json owner: non-numeric values"))
        return bail()  # the per-cell checks below compare owner values; a null would raise, not report
    if max(owner) > 17:
        out.append(("FAIL", f"world.json owner: max {max(owner)} outside [-2, 17]"))
    states = w.get("states") or []
    codes = [s.get("fips") for s in states]
    if codes != hk.codes():
        out.append(("FAIL", f"world.json states must be the 18 district codes in order, got {codes}"))
    else:
        out.append(("PASS", "world.json: 18 district states in code order"))
    # per-cell value ranges
    water = w.get("water") or []
    relief = w.get("relief") or []
    elev = w.get("elev") or []
    elev_max = w.get("elev_max") or []
    cover = w.get("cover") or []
    bad = [i for i in range(min(size, len(water))) if water[i] not in (0, 1, 2, 3)]
    if bad:
        out.append(("FAIL", f"world.json water: {len(bad)} cells outside 0..3 (first: {bad[:5]})"))
    bad = [i for i in range(min(size, len(relief))) if relief[i] not in (0, 1, 2, 3)]
    if bad:
        out.append(("FAIL", f"world.json relief: {len(bad)} cells outside 0..3"))
    bad = [i for i in range(min(size, len(cover))) if not (isinstance(cover[i], int) and 0 <= cover[i] <= 11)]
    if bad:
        out.append(("FAIL", f"world.json cover: {len(bad)} cells outside 0..11"))
    bad = [i for i in range(min(size, len(elev_max))) if not (isinstance(elev_max[i], int) and 0 <= elev_max[i] <= 9000)]
    if bad:
        out.append(("FAIL", f"world.json elev_max: {len(bad)} cells outside 0..9000"))
    depth = w.get("depth")
    if depth is not None:
        bad = [i for i in range(min(size, len(depth))) if depth[i] not in (-1, 0, 1, 2, 3)]
        if bad:
            out.append(("FAIL", f"world.json depth: {len(bad)} cells outside -1..3"))
        else:
            bad = [i for i in range(min(size, len(depth))) if (water[i] in (1, 2)) != (depth[i] >= 0)]
            if bad:
                out.append(("FAIL", f"world.json depth: {len(bad)} cells whose band disagrees with the water class"))
            else:
                out.append(("PASS", "world.json depth: a band on every sea cell, none on land or lakes"))
    shade = w.get("shade")
    if shade is not None:
        bad = [v for v in shade if not (is_num(v) and -100 <= v <= 100)]
        if bad:
            out.append(("FAIL", f"world.json shade: {len(bad)} values outside -100..100"))
    # water cells: relief flat, elevation <= 0
    bad = [i for i in range(min(size, len(water))) if water[i] != 0 and (relief[i] != 0 or (is_num(elev[i]) and elev[i] > 0))]
    if bad:
        out.append(("WARN", f"world.json: {len(bad)} water cells with relief != 0 or elevation > 0 (first: {bad[:5]})"))
    # pct shares
    pct = w.get("pct") or {}
    if set(pct) != set(PCT_KEYS):
        out.append(("FAIL", f"world.json pct keys {sorted(pct)} != {PCT_KEYS}"))
    else:
        bad = 0
        for k in PCT_KEYS:
            arr = pct[k]
            if len(arr) != size:
                out.append(("FAIL", f"world.json pct.{k}: length {len(arr)} != {size}"))
                continue
            bad += sum(1 for v in arr if not (isinstance(v, int) and 0 <= v <= 100))
            bad += sum(1 for i, v in enumerate(arr) if v and owner[i] < 0)
        if bad:
            out.append(("FAIL", f"world.json pct: {bad} invalid values or shares on non-HK cells"))
        else:
            out.append(("PASS", "world.json pct: shares 0..100 on HK land cells only"))
    proj = w.get("projection") or {}
    if not all(k in proj for k in ("min_x", "max_y", "margin", "lon0", "lat0")):
        out.append(("FAIL", "world.json projection must carry min_x, max_y, margin, lon0, lat0"))
    tables = w.get("tables") or {}
    for k in ("water", "relief", "cover", "notes"):
        if k not in tables:
            out.append(("FAIL", f"world.json tables missing {k}"))
    notice = w.get("notice") or {}
    if not notice.get("text") or not notice.get("boundary"):
        out.append(("FAIL", "world.json notice must carry text + boundary"))
    for r in w.get("rivers") or []:
        pts = r.get("pts") or []
        if len(pts) < 4 or len(pts) % 2:
            out.append(("FAIL", f"world.json river {r.get('name')!r}: pts must be pairs (>=2 points)"))
            break
    if out:
        for level, msg in out:
            emit(level, msg)
    else:
        emit("PASS", "world.json: contracts OK")
    return size


# ---------------------------------------------------------------- shared economic shape


def check_econ(rec: dict, where: str, year: int) -> list[tuple[str, str]]:
    out = []
    if rec.get("currency") != "HKD":
        out.append(("FAIL", f"{where}: currency {rec.get('currency')!r}, expected HKD"))
    y = rec.get("yields") or {}
    if set(y) != set(YIELD_KEYS):
        out.append(("FAIL", f"{where}: yields keys {sorted(y)} != {YIELD_KEYS}"))
    for k, v in y.items():
        if v is not None and not is_num(v):
            out.append(("FAIL", f"{where}: yields.{k} = {v!r} (number or null)"))
    g = rec.get("growth")
    if g is not None and not (is_num(g) and abs(g) <= 0.25):
        out.append(("FAIL", f"{where}: growth {g!r} outside ±25%"))
    gw = rec.get("growth_years")
    if gw is not None and (not isinstance(gw, list) or len(gw) != 2 or gw[1] != year):
        out.append(("FAIL", f"{where}: growth_years {gw} must end at the stats year {year}"))
    return out


# ---------------------------------------------------------------- cities.json


EDU_BANDS = ["primary_below", "lower_secondary", "upper_secondary",
             "post_secondary_non_degree", "post_secondary_degree"]


def check_education(rec: dict, where: str) -> list[tuple[str, str]]:
    """The latest GHS attainment block shared by cities.json and states.json (5 bands summing to ~100%)."""
    out = []
    edu = rec.get("education")
    if not isinstance(edu, dict):
        return [("FAIL", f"{where}: education missing")]
    if edu.get("year") != hk.STATS_YEAR:
        out.append(("FAIL", f"{where}: education.year {edu.get('year')!r}, expected {hk.STATS_YEAR}"))
    share = edu.get("share") or {}
    bands = [share.get(k) for k in EDU_BANDS]
    if not all(is_num(v) for v in bands):
        out.append(("FAIL", f"{where}: education.share bands {EDU_BANDS} must all be numbers"))
    elif not 99.0 <= sum(bands) <= 101.0:
        out.append(("FAIL", f"{where}: education bands sum to {sum(bands)}, expected ~100"))
    count = edu.get("count") or {}
    if not all(is_num(count.get(k)) for k in EDU_BANDS):
        out.append(("FAIL", f"{where}: education.count bands {EDU_BANDS} must all be numbers"))
    return out


def check_profile(rec: dict, where: str) -> list[tuple[str, str]]:
    """The latest GHS income and age blocks shared by cities.json and states.json."""
    out = []
    for key, hi in (("income", 1e9), ("age", 120)):
        blk = rec.get(key)
        if not isinstance(blk, dict):
            out.append(("FAIL", f"{where}: {key} missing"))
            continue
        if blk.get("year") != hk.STATS_YEAR:
            out.append(("FAIL", f"{where}: {key}.year {blk.get('year')!r}, expected {hk.STATS_YEAR}"))
        v = blk.get("median")
        if not (is_num(v) and 0 < v < hi):
            out.append(("FAIL", f"{where}: {key}.median {v!r} outside (0, {hi:g})"))
    old = ((rec.get("age") or {}).get("share") or {}).get("age_65_plus")
    if not (is_num(old) and 0 < old < 100):
        out.append(("FAIL", f"{where}: age.share.age_65_plus {old!r} outside (0, 100)"))
    return out


def check_tenure(rec: dict, where: str) -> list[tuple[str, str]]:
    """The latest GHS housing-tenure block: owner + tenant + other shares sum to ~100%."""
    out = []
    blk = rec.get("tenure")
    if not isinstance(blk, dict):
        return [("FAIL", f"{where}: tenure missing")]
    if blk.get("year") != hk.STATS_YEAR:
        out.append(("FAIL", f"{where}: tenure.year {blk.get('year')!r}, expected {hk.STATS_YEAR}"))
    share = blk.get("share") or {}
    groups = [share.get(k) for k in ("owner", "tenant", "other")]
    if not all(is_num(v) for v in groups):
        out.append(("FAIL", f"{where}: tenure.share must have numeric owner/tenant/other"))
    elif not 99.0 <= sum(groups) <= 101.0:
        out.append(("FAIL", f"{where}: tenure shares sum to {sum(groups)}, expected ~100"))
    count = blk.get("count") or {}
    if not all(is_num(count.get(k)) for k in ("owner", "tenant", "other")):
        out.append(("FAIL", f"{where}: tenure.count must have numeric owner/tenant/other"))
    return out


def check_cities(rows, world_size: int) -> None:
    if rows is None:
        emit("FAIL", "cities.json missing (run: uv run python -m pipeline build cities)")
        return
    out = []
    if len(rows) != 18:
        out.append(("FAIL", f"cities.json has {len(rows)} rows, expected 18"))
    ids = [r.get("id") for r in rows]
    if sorted(ids) != hk.codes():
        out.append(("FAIL", f"cities.json ids are not the 18 district codes: {ids}"))
    pops = [r.get("population") for r in rows]
    if any(p is None for p in pops):
        out.append(("WARN", "cities.json: some districts have no population"))
    elif pops == sorted(pops, reverse=True):  # None is unorderable against ints; the WARN above covers it
        out.append(("PASS", "cities.json: sorted by population descending"))
    else:
        out.append(("FAIL", "cities.json not sorted by population descending"))
    for r in rows:
        out += check_econ(r, f"cities.json {r.get('id')}", hk.STATS_YEAR)
        fp = r.get("footprint") or []
        if not fp:
            out.append(("FAIL", f"cities.json {r.get('id')}: empty footprint"))
            continue
        if fp != sorted(fp):
            out.append(("FAIL", f"cities.json {r.get('id')}: footprint not sorted"))
        if r.get("cell") not in fp:
            out.append(("FAIL", f"cities.json {r.get('id')}: own cell not in footprint"))
        if len(r.get("peers") or []) != 5:
            out.append(("FAIL", f"cities.json {r.get('id')}: peers != 5"))
        if r.get("states") != [r.get("id")]:
            out.append(("FAIL", f"cities.json {r.get('id')}: states must be [own code]"))
        if r.get("counties") != []:
            out.append(("FAIL", f"cities.json {r.get('id')}: counties must be [] (no county tier)"))
        out += check_education(r, f"cities.json {r.get('id')}")
        out += check_profile(r, f"cities.json {r.get('id')}")
        out += check_tenure(r, f"cities.json {r.get('id')}")
        ranks = r.get("ranks") or {}
        for key in ("population", "growth", *YIELD_KEYS):
            v = ranks.get(key, "missing")
            if v == "missing":
                out.append(("FAIL", f"cities.json {r.get('id')}: ranks missing {key}"))
    # ranks must be permutations of 1..N over the districts with a value
    for key in ("population", "growth", *YIELD_KEYS):
        vals = [r.get("ranks", {}).get(key) for r in rows]
        have = sorted(v for v in vals if v is not None)
        if have and have != list(range(1, len(have) + 1)):
            out.append(("FAIL", f"cities.json ranks.{key} is not a permutation of 1..{len(have)}: {have}"))
    if not out:
        emit("PASS", "cities.json: contracts OK")
    for level, msg in out:
        emit(level, msg)


# ---------------------------------------------------------------- states.json


def check_states(rows, world) -> None:
    if rows is None:
        emit("FAIL", "states.json missing (run: uv run python -m pipeline build states)")
        return
    out = []
    wcodes = [s.get("fips") for s in (world or {}).get("states") or []]
    if wcodes and [r.get("fips") for r in rows] != wcodes:
        out.append(("FAIL", "states.json order disagrees with world.json states"))
    if len(rows) != 18:
        out.append(("FAIL", f"states.json has {len(rows)} rows, expected 18"))
    for r in rows:
        out += check_econ(r, f"states.json {r.get('fips')}", hk.STATS_YEAR)
        out += check_education(r, f"states.json {r.get('fips')}")
        out += check_profile(r, f"states.json {r.get('fips')}")
        out += check_tenure(r, f"states.json {r.get('fips')}")
        lab = r.get("label")
        if lab is not None:
            if not all(k in lab for k in ("x", "y", "angle", "size")):
                out.append(("FAIL", f"states.json {r.get('fips')}: label missing keys"))
        land = r.get("land")
        if land is not None:
            if set(land) != set(PCT_KEYS):
                out.append(("FAIL", f"states.json {r.get('fips')}: land keys != {PCT_KEYS}"))
            else:
                for k, v in land.items():
                    if not (is_num(v) and 0 <= v <= 1):
                        out.append(("FAIL", f"states.json {r.get('fips')}: land.{k} = {v!r} outside 0..1"))
        en = r.get("energy")
        if en is not None:
            if en.get("unit") != "MW":
                out.append(("FAIL", f"states.json {r.get('fips')}: energy unit != MW"))
            bt = en.get("by_type") or {}
            if abs(sum(bt.values()) - (en.get("total") or 0)) > 1:
                out.append(("FAIL", f"states.json {r.get('fips')}: energy total != sum(by_type)"))
    if not out:
        emit("PASS", "states.json: contracts OK")
    for level, msg in out:
        emit(level, msg)


# ---------------------------------------------------------------- nation.json


def check_nation(nat, year: int) -> None:
    if nat is None:
        emit("FAIL", "nation.json missing")
        return
    out = []
    if nat.get("currency") != "HKD":
        out.append(("FAIL", f"nation.json currency {nat.get('currency')!r}, expected HKD"))
    if nat.get("year") != year:
        out.append(("FAIL", f"nation.json year {nat.get('year')!r}, expected {year}"))
    out += check_econ(nat.get("nation") or {}, "nation.json nation", year)
    ys = nat.get("yields") or []
    if [y.get("key") for y in ys] != YIELD_KEYS:
        out.append(("FAIL", f"nation.json yields keys {[y.get('key') for y in ys]} != {YIELD_KEYS}"))
    for y in ys:
        for k in ("icon", "emoji", "label", "color", "unit", "basis", "coverage", "description"):
            if k not in y:
                out.append(("FAIL", f"nation.json yield {y.get('key')}: missing {k}"))
        if y.get("unit") not in ("persons", "cny", "hkd"):
            out.append(("FAIL", f"nation.json yield {y.get('key')}: unit {y.get('unit')!r}"))
    inds = nat.get("industries") or {}
    if not inds:
        out.append(("WARN", "nation.json industries empty"))
    if not nat.get("rule"):
        out.append(("FAIL", "nation.json rule missing"))
    if not out:
        emit("PASS", "nation.json: contracts OK")
    for level, msg in out:
        emit(level, msg)


# ---------------------------------------------------------------- infrastructure / resources / wonders


def network_components(entries, scale=1.0, tol=0.5):
    """(component count, largest component's share of entries) for a polyline network: endpoints within
    `tol` km join (3×3 bucket scan). The tolerance absorbs the short connector roads the extract does not
    carry (tertiary / service ways), whose absence leaves dangling chain ends at real junctions; a network
    chopped into fragments (the bug the proximity dedupe caused) shows up here as a small largest share."""
    n = len(entries)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    buckets: dict = {}
    ends = []
    for e in entries:
        if isinstance(e[2], list):  # v2 polyline
            line = e[2]
            ends.append(((line[0] * scale, line[1] * scale), (line[-2] * scale, line[-1] * scale)))
        else:  # v1 link [a, b, cls, name]
            ends.append(None)
    for i, pair in enumerate(ends):
        if pair is None:
            continue
        for pt in pair:
            gx, gy = int(pt[0] // tol), int(pt[1] // tol)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for j in buckets.get((gx + dx, gy + dy), ()):
                        for other in ends[j]:
                            if abs(other[0] - pt[0]) <= tol and abs(other[1] - pt[1]) <= tol:
                                ri, rj = find(i), find(j)
                                if ri != rj:
                                    parent[rj] = ri
            buckets.setdefault((gx, gy), []).append(i)
    sizes = Counter(find(i) for i in range(n) if ends[i] is not None)
    if not sizes:
        return 0, 0.0
    return len(sizes), max(sizes.values()) / sum(sizes.values())


def check_infrastructure(infra) -> None:
    if infra is None:
        emit("NOTE", "infrastructure.json missing (optional in tests)")
        return
    out = []
    tiers = infra.get("rail_tiers") or []
    classes = infra.get("road_classes") or []
    if not tiers:
        out.append(("FAIL", "infrastructure.json rail_tiers empty"))
    if not classes:
        out.append(("FAIL", "infrastructure.json road_classes empty"))
    n = 0
    for entry in infra.get("roads") or []:
        n += 1
        if isinstance(entry[2], list):  # v2 polyline [cls, name, [x0, y0, …]]
            if not (is_num(entry[0]) and entry[0] < len(classes)
                    and len(entry[2]) >= 4 and len(entry[2]) % 2 == 0 and all(is_num(v) for v in entry[2])):
                out.append(("FAIL", f"infrastructure.json roads: bad polyline {entry[0]!r}/{entry[1]!r}"))
                break
        elif not (is_num(entry[0]) and is_num(entry[1]) and entry[2] < len(classes)):
            out.append(("FAIL", f"infrastructure.json roads: bad link {entry}"))
            break
    for entry in infra.get("rail") or []:
        n += 1
        if isinstance(entry[2], list):  # v2 polyline [tier, name, [x0, y0, …]]
            if not (is_num(entry[0]) and entry[0] < len(tiers)
                    and len(entry[2]) >= 4 and len(entry[2]) % 2 == 0 and all(is_num(v) for v in entry[2])):
                out.append(("FAIL", f"infrastructure.json rail: bad polyline {entry[0]!r}/{entry[1]!r}"))
                break
        elif not (is_num(entry[0]) and is_num(entry[1]) and entry[2] < len(tiers)):
            out.append(("FAIL", f"infrastructure.json rail: bad link {entry}"))
            break
    # connectivity guard (v2 polylines): a road network chopped into fragments is the bug this catches.
    # Rail gets no component guard: MTR lines cross but do not connect at grade in OSM, so its component
    # count is the number of lines, not a health signal — the build checks its kilometres against source.
    scale = infra.get("coord_scale") or 1
    roads_e = infra.get("roads") or []
    if roads_e and isinstance(roads_e[0][2], list):
        comps, share = network_components(roads_e, scale)
        if share < 0.75:
            out.append(("WARN", f"road network fragmented: {comps} components, largest only {share:.0%} of polylines"))
    for a in infra.get("airports") or []:
        for k in ("id", "name", "x", "y", "cell"):
            if k not in a:
                out.append(("FAIL", f"infrastructure.json airport missing {k}"))
    for p in infra.get("ports") or []:
        for k in ("id", "name", "x", "y", "cell"):
            if k not in p:
                out.append(("FAIL", f"infrastructure.json port missing {k}"))
    if not out:
        emit("PASS", f"infrastructure.json: {len(infra.get('roads') or [])} road + {len(infra.get('rail') or [])} rail links, "
                     f"{len(infra.get('airports') or [])} airports, {len(infra.get('ports') or [])} ports")
    for level, msg in out:
        emit(level, msg)


def check_resources(res) -> None:
    if res is None:
        emit("NOTE", "resources.json missing (optional in tests)")
        return
    out = []
    types = {t.get("id"): t for t in res.get("types") or []}
    items = res.get("items") or []
    for it in items:
        if it.get("type") not in types:
            out.append(("FAIL", f"resources.json item {it.get('name')!r}: unknown type {it.get('type')!r}"))
        if it.get("state") not in hk.DISTRICTS:
            out.append(("FAIL", f"resources.json item {it.get('name')!r}: state {it.get('state')!r} not a district"))
        if it.get("county") is not None:
            out.append(("FAIL", f"resources.json item {it.get('name')!r}: county must be null (no county tier)"))
        if it.get("value") == 0:
            out.append(("WARN", f"resources.json item {it.get('name')!r}: value 0 (should be null)"))
    summary = res.get("summary") or {}
    national = summary.get("national") or {}
    for tid, agg in national.items():
        s = [it for it in items if it.get("type") == tid]
        if agg.get("count") != len(s):
            out.append(("FAIL", f"resources.json summary.national.{tid}: count {agg.get('count')} != {len(s)} items"))
    if not out:
        emit("PASS", f"resources.json: {len(items)} items, {len(types)} types")
    for level, msg in out:
        emit(level, msg)


def check_wonders(won) -> None:
    if won is None:
        emit("NOTE", "wonders.json missing (optional in tests)")
        return
    out = []
    rules = {r.get("id"): r for r in won.get("rules") or []}
    items = won.get("wonders") or []
    for w in items:
        r = rules.get(w.get("rule"))
        if r is None:
            out.append(("FAIL", f"wonders.json {w.get('id')}: unknown rule {w.get('rule')!r}"))
        elif w.get("kind") not in (r.get("kinds") or [r.get("kind")]):
            out.append(("FAIL", f"wonders.json {w.get('id')}: kind {w.get('kind')!r} not in rule kinds"))
        if w.get("state") not in hk.DISTRICTS:
            out.append(("FAIL", f"wonders.json {w.get('id')}: state {w.get('state')!r} not a district"))
        for k in ("name", "x", "y", "cell", "desc"):
            if k not in w:
                out.append(("FAIL", f"wonders.json {w.get('id')}: missing {k}"))
    if not out:
        emit("PASS", f"wonders.json: {len(items)} wonders, {len(rules)} rules")
    for level, msg in out:
        emit(level, msg)


def check_sources(sources) -> None:
    if sources is None:
        emit("FAIL", "sources.json missing (run: uv run python -m pipeline build catalog)")
        return
    out = []
    if not isinstance(sources, list) or not sources:
        out.append(("FAIL", "sources.json must be a non-empty list"))
    for s in sources or []:
        for k in ("id", "title", "publisher", "license", "description", "used_for", "vintage", "files", "used_by"):
            if k not in s:
                out.append(("FAIL", f"sources.json {s.get('id')}: missing {k}"))
        for f in s.get("files") or []:
            for k in ("file", "url", "retrieved", "sha256", "bytes"):
                if k not in f:
                    out.append(("FAIL", f"sources.json {s.get('id')} file {f.get('file')}: missing {k}"))
                    break
    if not out:
        emit("PASS", f"sources.json: {len(sources)} sources")
    for level, msg in out:
        emit(level, msg)


# ---------------------------------------------------------------- main


def main(argv=None) -> int:
    world = load("world.json")
    size = check_world(world)
    cities = load("cities.json")
    check_cities(cities, size)
    check_states(load("states.json"), world)
    nat = load("nation.json")
    check_nation(nat, hk.STATS_YEAR)
    check_infrastructure(load("infrastructure.json"))
    check_resources(load("resources.json"))
    check_wonders(load("wonders.json"))
    check_sources(load("sources.json"))

    # data-quality notes (not contract failures)
    if world and size:
        owner = world.get("owner") or []
        land = sum(1 for o in owner if o >= 0)
        foreign = sum(1 for o in owner if o == -2)
        water = size - land - foreign
        emit("NOTE", f"world: {land} HK land hexes, {foreign} foreign, {water} water "
                     f"(grid {world['grid']['cols']}×{world['grid']['rows']} at {world['grid']['radius']:g} km)")
        lakes = sum(1 for x in (world.get("water") or []) if x == 3)
        emit("NOTE", f"world: {lakes} lake/reservoir hexes; {len(world.get('rivers') or [])} river pieces; "
                     f"{len(world.get('lakes') or [])} labelled reservoirs")
    if cities:
        covered = sum(len(r.get("footprint") or []) for r in cities)
        owner = (world or {}).get("owner") or []
        land = sum(1 for o in owner if o >= 0)
        if covered != land:
            emit("WARN", f"city footprints cover {covered} cells but {land} land hexes exist")
        else:
            emit("PASS", f"city footprints tile the {land} land hexes exactly")
        zero = [(r["id"], k) for r in cities for k, v in (r.get("yields") or {}).items() if v == 0]
        if zero:
            emit("WARN", f"yields with value 0 (should be null): {zero[:6]}")

    # builder checks
    from .build import BUILDERS
    for name, mod in BUILDERS.items():
        fn = getattr(mod, "check", None)
        if not callable(fn):
            continue
        try:
            lines = fn(WEB_DATA)
        except Exception as exc:  # a raising check is a FAIL
            emit("FAIL", f"{name}: check raised {exc!r}")
            continue
        for level, msg in lines:
            emit(level, f"{name}: {msg}")

    width = max(len(m) for _, m in RESULTS)
    fails = 0
    for level, msg in RESULTS:
        print(f"[{level}] {msg}")
        if level == "FAIL":
            fails += 1
    print(f"\n{len(RESULTS)} lines: {sum(1 for l, _ in RESULTS if l == 'PASS')} PASS, "
          f"{sum(1 for l, _ in RESULTS if l == 'NOTE')} NOTE, "
          f"{sum(1 for l, _ in RESULTS if l == 'WARN')} WARN, {fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())