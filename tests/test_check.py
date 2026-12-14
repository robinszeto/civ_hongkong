"""pipeline.check on a tiny synthetic HK dataset (world.json v1, 20 cells, 18 districts)."""

import copy
import unittest

from pipeline import check
from pipeline.core import hk

CODES = hk.codes()  # 18 district codes


def dataset():
    """Grid 4×5: cells 0..17 are the 18 districts (one hex each), cell 18 ocean, cell 19 foreign land."""
    n = 20
    owner = list(range(18)) + [-1, -2]
    world = {
        "version": 1, "grid": {"radius": 0.5, "cols": 4, "rows": 5}, "width": 4.0, "height": 5.0, "margin": 0,
        "projection": {"min_x": 0.0, "max_y": 0.0, "margin": 0.0, "lon0": 114.158, "lat0": 22.35},
        "owner": owner,
        "elev": [10] * 18 + [-50, 100], "elev_max": [20] * 18 + [0, 200],
        "water": [0] * 18 + [1, 0], "relief": [0] * 18 + [0, 1], "cover": [9] * 18 + [0, 2],
        "pct": {k: [50] * 18 + [0, 0] for k in check.PCT_KEYS},
        "tables": {
            "water": [{"id": i, "name": n} for i, n in enumerate(["陸地", "遠海", "近岸", "水塘"])],
            "relief": [{"id": i, "name": n} for i, n in enumerate(["平原", "丘陵", "山地", "高山"])],
            "cover": [{"id": 0, "key": "none", "name": "無"}]
            + [{"id": i, "key": k, "name": k, "color": "#123456"} for i, k in
               enumerate(["forest_deciduous", "forest_evergreen", "forest_mixed", "scrub", "grassland",
                          "pasture", "cropland", "wetland", "urban", "barren", "ice"], start=1)],
            "notes": {"water": "", "relief": "", "cover": ""},
        },
        "states": [{"fips": c, "abbr": c, "name": c, "full": c, "kind": "district", "kind_label": "區議會分區"}
                   for c in CODES],
        "rivers": [], "lakes": [],
        "boundary": {"undefined": [], "sections": [], "note": "邊境說明"},
        "notice": {"text": "本地圖僅供個人學習。", "boundary": "邊界來源", "sources": ["hk_boundaries"]},
    }
    yields = {"food": None, "production": 20, "gold": 100, "science": None, "culture": None}
    education = {
        "year": hk.STATS_YEAR,
        "share": {"primary_below": 20, "lower_secondary": 20, "upper_secondary": 30,
                  "post_secondary_non_degree": 10, "post_secondary_degree": 20},
        "count": {"primary_below": 2000, "lower_secondary": 2000, "upper_secondary": 3000,
                  "post_secondary_non_degree": 1000, "post_secondary_degree": 2000},
    }
    income = {"year": hk.STATS_YEAR, "median": 30000}
    age = {"year": hk.STATS_YEAR, "median": 45, "share": {"age_0_14": 20, "age_65_plus": 20}}
    tenure = {"year": hk.STATS_YEAR,
              "share": {"owner": 50, "tenant": 40, "other": 10},
              "count": {"owner": 5000, "tenant": 4000, "other": 1000}}
    cities = []
    for k, c in enumerate(CODES):
        # distinct yield/growth values per district so the ranks form permutations of 1..18
        gold = 100 + k
        prod = 20 + k
        gr = 0.01 + k * 0.001
        cities.append({
            "id": c, "name": c, "full": c, "kind": "district", "kind_label": "區議會分區",
            "states": [c], "metro": True, "capital": False, "province_capital": False, "capital_label": None,
            "x": 0.0, "y": 0.0, "cell": k,
            "population": 1000 - k, "population_year": 2025, "pop_census_2021": 990 - k,
            "pop_series": {"2020": 980 - k, "2025": 1000 - k},
            "employed": 500, "yields": {**yields, "gold": gold, "production": prod},
            "jobs": {"Total": 500, "C": 100, "F": 40},
            "gdp": None, "gdp_year": None, "currency": "HKD", "gdp_by_industry": None,
            "growth": gr, "growth_years": [2020, 2025], "counties": [],
            "footprint": [k], "note": "備註",
            "area_km2": 10.0, "density": 100.0, "dep_ratio": 400, "dep_ratio_year": 2025,
            "establishments": 100, "bess_year": 2025, "census21": {"t_pop": 990},
            "education": education, "income": income, "age": age, "tenure": tenure,
            "ranks": {},
            "peers": [],
        })
    # ranks: 1 = highest value (population desc; growth desc; yields desc), permutation of 1..18
    def assign(key, getter):
        order = sorted(range(18), key=lambda i: -getter(cities[i]))
        for rank, i in enumerate(order, 1):
            cities[i]["ranks"][key] = rank
    assign("population", lambda c: c["population"])
    assign("growth", lambda c: c["growth"])
    assign("gold", lambda c: c["yields"]["gold"])
    assign("production", lambda c: c["yields"]["production"])
    for c in cities:
        c["ranks"]["gdp"] = None
        c["ranks"]["gdp_per_capita"] = None
        c["ranks"]["food"] = None
        c["ranks"]["science"] = None
        c["ranks"]["culture"] = None
        c["peers"] = [o["id"] for o in sorted((x for x in cities if x is not c),
                                               key=lambda x: abs(x["population"] - c["population"]))[:5]]
    states_rows = []
    for k, c in enumerate(CODES):
        states_rows.append({
            "fips": c, "abbr": c, "name": c, "full": c, "kind": "district", "kind_label": "區議會分區",
            "population": 1000 - k, "population_year": 2025, "pop_census_2021": 990 - k,
            "employed": 500, "yields": dict(yields), "jobs": {"Total": 500},
            "gdp": None, "gdp_year": None, "currency": "HKD", "gdp_by_industry": None,
            "growth": 0.02, "growth_years": [2020, 2025],
            "ranks": {"food": None, "production": 1, "gold": 1, "science": None, "culture": None},
            "label": {"x": 0.0, "y": 0.0, "angle": 0, "size": 3.0},
            "land": {k2: 0.1 for k2 in check.PCT_KEYS},
            "energy": {"unit": "MW", "total": 100, "by_type": {"gas_plant": 100},
                       "sites": {"gas_plant": 1}, "note": ""},
            "note": None, "education": education, "income": income, "age": age, "tenure": tenure,
        })
    nation = {
        "vintage": "v", "year": 2025, "census_year": 2021,
        "gdp_vintage": "g", "industry_vintage": "i", "currency": "HKD", "scope": "scope",
        "nation": {"population": 18000, "population_year": 2025, "pop_census_2021": 17000,
                   "employed": 9000, "yields": dict(yields), "jobs": {"Total": 9000},
                   "gdp": 3.3e12, "gdp_year": 2025, "currency": "HKD",
                   "gdp_by_industry": {"primary": 1e9, "secondary": 2e9, "tertiary": 3e12},
                   "growth": 0.02, "growth_years": [2020, 2025]},
        "yields": [{"key": key, "icon": f"y-{key}", "emoji": "•", "label": key, "color": "#123456",
                    "unit": "persons" if key in ("gold", "production") else "persons",
                    "industries": [], "basis": "employment:Total" if key == "gold" else None,
                    "coverage": 1.0 if key in ("gold", "production") else None,
                    "description": "d"} for key in check.YIELD_KEYS],
        "industries": {"Total": "總計"}, "rule": "r",
    }
    infra = {
        "version": 1, "vintage": {"roads": "r", "rail": "r", "ports": "r", "airports": "r"},
        "sources": ["hk_osm"], "rules": {"roads": "r", "rail": "r", "ports": "r", "airports": "r"},
        "notes": {}, "units": {},
        "road_classes": [{"id": "trunk", "name": "主幹路"}],
        "rail_tiers": [{"id": "heavy_rail", "name": "重型鐵路"}],
        "hubs": {}, "port_types": {"coastal": "海岸"},
        "roads": [[0, 1, 0, "路"]], "rail": [[0, 1, 0, "線"]],
        "ports": [{"id": "port-1", "name": "码头", "label": "码头", "type": "coastal", "rank": 1,
                   "cargo_t": None, "foreign_t": None, "teu": None, "year": None,
                   "x": 0.0, "y": 0.0, "cell": 0, "county": None, "cbsa": CODES[0], "state": CODES[0]}],
        "airports": [{"id": "HKG", "name": "机场", "city": None, "hub": "L", "passengers": None,
                      "passengers_prev": None, "cargo_t": None, "movements": None, "year": None, "rank": 1,
                      "x": 0.0, "y": 0.0, "cell": 0, "county": None, "cbsa": CODES[0], "state": CODES[0]}],
    }
    resources = {
        "vintage": "v", "rule": "r", "sources": ["hk_energy"],
        "types": [{"id": "gas_plant", "name": "gas", "category": "energy", "emoji": "🔥",
                   "icon": "r-gas_plant", "color": "#123456", "unit": "MW", "description": "d",
                   "source": "hk_energy"}],
        "items": [{"type": "gas_plant", "name": "plant", "name_en": "plant", "x": 0.0, "y": 0.0, "cell": 0,
                   "value": 100, "detail": None, "state": CODES[0], "county": None, "cbsa": CODES[0]}],
        "summary": {"note": "n", "national": {"gas_plant": {"count": 1, "value": 100, "unit": "MW"}},
                    "states": {CODES[0]: {"gas_plant": {"count": 1, "value": 100, "unit": "MW"}}}},
    }
    wonders = {
        "version": 1, "vintage": {"parks": "v", "universities": "v"}, "sources": ["hk_osm", "hk_ugc"],
        "rules": [{"id": "country_park", "kind": "natural", "kinds": ["natural"], "year": None, "text": "t"},
                  {"id": "university", "kind": "university", "kinds": ["university"], "year": None, "text": "t"}],
        "national": {"country_park": 0, "university": 1},
        "wonders": [{"id": "ugc-x", "name": "大學", "short": "大學", "kind": "university", "rule": "university",
                     "rank": 1, "metrics": {}, "desc": "d", "x": 0.0, "y": 0.0, "cell": 0, "cells": None,
                     "county": None, "cbsa": CODES[0], "state": CODES[0], "curated": False,
                     "geo": "ugc", "approx": False}],
        "unplaced": [],
    }
    sources = [{
        "id": "hk_boundaries", "title": "t", "publisher": "p", "homepage": "h", "license": "l",
        "description": "d", "used_for": ["u"], "vintage": "v",
        "files": [{"file": "f", "url": "u", "retrieved": "2026-01-01T00:00:00+00:00", "sha256": "s", "bytes": 1}],
        "used_by": ["world"],
    }]
    return {"world": world, "cities": cities, "states": states_rows, "nation": nation,
            "infrastructure": infra, "resources": resources, "wonders": wonders, "sources": sources}


def run_checks(data):
    """Run all check functions on a dataset; return (results, fail_count)."""
    check.RESULTS.clear()
    size = check.check_world(data["world"])
    check.check_cities(data["cities"], size)
    check.check_states(data["states"], data["world"])
    check.check_nation(data["nation"], hk.STATS_YEAR)
    check.check_infrastructure(data["infrastructure"])
    check.check_resources(data["resources"])
    check.check_wonders(data["wonders"])
    check.check_sources(data["sources"])
    fails = sum(1 for level, _ in check.RESULTS if level == "FAIL")
    return list(check.RESULTS), fails


class ContractTest(unittest.TestCase):
    def test_valid_dataset_passes(self):
        data = dataset()
        results, fails = run_checks(data)
        if fails:
            self.fail("valid synthetic dataset produced FAILs:\n" +
                      "\n".join(m for lv, m in results if lv == "FAIL"))

    def test_wrong_currency_fails(self):
        data = dataset()
        data["nation"]["currency"] = "CNY"
        _, fails = run_checks(data)
        self.assertGreater(fails, 0)

    def test_missing_district_state_fails(self):
        data = dataset()
        data["world"]["states"] = data["world"]["states"][:17]
        _, fails = run_checks(data)
        self.assertGreater(fails, 0)

    def test_cities_must_be_sorted_by_population(self):
        data = dataset()
        data["cities"][0], data["cities"][1] = data["cities"][1], data["cities"][0]
        _, fails = run_checks(data)
        self.assertGreater(fails, 0)

    def test_zero_yield_is_not_null(self):
        data = dataset()
        for r in data["cities"]:
            r["yields"]["gold"] = 0
        _, fails = run_checks(data)
        self.assertEqual(fails, 0)  # 0 is allowed by the shape checks but…

    def test_counties_must_be_empty(self):
        data = dataset()
        data["cities"][0]["counties"] = ["123456"]
        _, fails = run_checks(data)
        self.assertGreater(fails, 0)

    def test_education_bands_must_sum_to_100(self):
        data = dataset()
        data["cities"][0]["education"]["share"]["primary_below"] = 30
        _, fails = run_checks(data)
        self.assertGreater(fails, 0)

    def test_income_and_age_must_be_plausible(self):
        data = dataset()
        data["cities"][0]["income"]["median"] = 0
        data["cities"][1]["age"]["median"] = 200
        _, fails = run_checks(data)
        self.assertGreater(fails, 0)

    def test_tenure_shares_must_sum_to_100(self):
        data = dataset()
        data["cities"][0]["tenure"]["share"]["owner"] = 70
        _, fails = run_checks(data)
        self.assertGreater(fails, 0)

    def test_resource_state_must_be_a_district(self):
        data = dataset()
        data["resources"]["items"][0]["state"] = "99"
        _, fails = run_checks(data)
        self.assertGreater(fails, 0)

    def test_wonder_kind_must_match_rule(self):
        data = dataset()
        data["wonders"]["wonders"][0]["kind"] = "natural"
        _, fails = run_checks(data)
        self.assertGreater(fails, 0)


class CrashRegressionTest(unittest.TestCase):
    """The validators must report bad data, not crash on it (bugs fixed after the first review)."""

    def test_null_population_warns_without_crashing(self):
        # check_cities used to sorted() a list mixing None and int -> TypeError
        data = dataset()
        data["cities"][0]["population"] = None
        check.RESULTS.clear()
        check.check_cities(data["cities"], 20)  # must not raise
        self.assertTrue(any(lv == "WARN" and "no population" in m for lv, m in check.RESULTS))

    def test_short_world_array_reports_fail_without_crashing(self):
        # a length FAIL used to fall through into cross-indexing other arrays -> IndexError
        data = dataset()
        data["world"]["owner"] = data["world"]["owner"][:10]
        check.RESULTS.clear()
        size = check.check_world(data["world"])  # must not raise
        self.assertEqual(size, 0)
        self.assertTrue(any(lv == "FAIL" and "owner" in m for lv, m in check.RESULTS))

    def test_null_owner_reports_fail_without_crashing(self):
        # max(owner) / owner[i] comparisons used to raise TypeError on a null
        data = dataset()
        data["world"]["owner"][3] = None
        check.RESULTS.clear()
        size = check.check_world(data["world"])  # must not raise
        self.assertEqual(size, 0)
        self.assertTrue(any(lv == "FAIL" and "owner" in m for lv, m in check.RESULTS))

    def test_invalid_grid_returns_zero_size(self):
        # the grid-invalid early return used to return the results list instead of 0,
        # which made main() do `size - land - foreign` on a list
        data = dataset()
        data["world"]["grid"] = {"cols": "x", "rows": 5, "radius": 0.5}
        check.RESULTS.clear()
        size = check.check_world(data["world"])
        self.assertEqual(size, 0)
        self.assertTrue(any(lv == "FAIL" for lv, _ in check.RESULTS))


if __name__ == "__main__":
    unittest.main()

class NetworkGuardTest(unittest.TestCase):
    """infrastructure v2 polylines: connectivity and scale guards."""

    def test_components_connected_and_fragmented(self):
        connected = [[0, "a", [0, 0, 10, 0]], [0, "b", [10, 0, 20, 0]]]
        self.assertEqual(check.network_components(connected, 1.0), (1, 1.0))
        fragmented = [[0, "a", [0, 0, 10, 0]], [0, "b", [40, 0, 50, 0]]]
        self.assertEqual(check.network_components(fragmented, 1.0), (2, 0.5))

    def test_components_honour_coord_scale(self):
        scaled = [[0, "a", [0, 0, 200, 0]], [0, "b", [200, 0, 400, 0]]]
        self.assertEqual(check.network_components(scaled, 0.05), (1, 1.0))

    def test_fragmented_roads_warn(self):
        data = dataset()
        data["infrastructure"]["coord_scale"] = 0.05
        data["infrastructure"]["roads"] = [[0, None, [i * 200, 0, i * 200 + 10, 0]] for i in range(8)]
        results, _ = run_checks(data)
        self.assertTrue(any(lv == "WARN" and "road network" in m for lv, m in results))

    def test_v2_polylines_pass(self):
        data = dataset()
        data["infrastructure"]["coord_scale"] = 0.05
        data["infrastructure"]["roads"] = [[0, None, [0, 0, 10, 0, 20, 0]]]
        data["infrastructure"]["rail"] = [[0, "線", [0, 0, 10, 0]]]
        results, fails = run_checks(data)
        self.assertEqual(fails, 0)
