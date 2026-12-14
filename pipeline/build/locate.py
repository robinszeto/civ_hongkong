"""Shared geography for site builders (infrastructure, resources, wonders): lon/lat → map km → hex → district.

A helper module (no build()), so the registry does not run it. Reads the `_world` interim (docs/HK_PLAN.md §5.1)
and web/data/cities.json when it exists.

Hong Kong has no county tier: a site's `county` is always null, `cbsa` (the legacy "city" key) is the district
code of the hex holding the site, and `state` is the same district code (the 18 districts are both the map's
states and its banner cities). Keys follow the legacy web/data names so the frontend keeps working: `state` =
district code, `cbsa` = district code.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.geo import MapProjection, Shape
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim


def _d2(a, b) -> float:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


class Locator:
    """lon/lat → (x, y, HK land cell) and map km → district code."""

    def __init__(self, world: dict | None = None, *, cities: list | None = None):
        world = world if world is not None else load_interim("_world")
        self.world = world
        self.proj = MapProjection(**world["projection"])
        self.grid = HexGrid(**world["grid"])
        self.owner = world["owner"]
        self.codes = list(world["states"])  # district code per owner index
        if cities is None:
            path = WEB_DATA / "cities.json"
            cities = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        self.cities = {c["id"]: c for c in cities}

    # --- cells --------------------------------------------------------------------------------------------

    def land_cell(self, x: float, y: float, rings: int = 1) -> int:
        """The HK land cell (owner >= 0) at x/y, else the nearest one within `rings` rings; -1 if none."""
        cell = self.grid.cell_at(x, y)
        if cell < 0:
            return -1
        if self.owner[cell] >= 0:
            return cell
        seen, frontier = {cell}, [cell]
        for _ in range(rings):
            ring = [n for c in frontier for n in self.grid.neighbours(c) if n not in seen]
            seen.update(ring)
            land = [n for n in ring if self.owner[n] >= 0]
            if land:
                return min(land, key=lambda n: _d2(self.grid.center(*self.grid.col_row(n)), (x, y)))
            frontier = ring
        return -1

    def place(self, lon: float, lat: float, rings: int = 1):
        """(x, y, cell) for a lon/lat point; cell -1 when no HK land cell is within `rings` rings."""
        x, y = self.proj(lon, lat)
        return x, y, self.land_cell(x, y, rings)

    def settle(self, x: float, y: float, cell: int) -> tuple[float, float]:
        """Rounded x/y, moved to the cell centre when the point is not inside its cell (snapped offshore sites)."""
        x, y = round(x, 2), round(y, 2)
        if self.grid.cell_at(x, y) != cell:
            x, y = (round(v, 2) for v in self.grid.center(*self.grid.col_row(cell)))
        return x, y

    def covered_cells(self, shapes: list[Shape]) -> list[int]:
        """HK land cells whose centre lies inside any of the shapes (shapes in map km)."""
        g, out = self.grid, set()
        dy = 1.5 * g.radius
        for s in shapes:
            x0, y0, x1, y1 = s.bbox
            for row in range(max(0, int(y0 / dy) - 1), min(g.rows, int(y1 / dy) + 2)):
                for col in range(g.cols):
                    cx, cy = g.center(col, row)
                    if x0 <= cx <= x1 and y0 <= cy <= y1 and s.contains(cx, cy):
                        idx = g.index(col, row)
                        if self.owner[idx] >= 0:
                            out.add(idx)
        return sorted(out)

    # --- administrative lookups ----------------------------------------------------------------------------

    def district_of(self, cell: int | None) -> str | None:
        """The district code owning the cell, or None."""
        if cell is not None and cell >= 0 and self.owner[cell] >= 0:
            return self.codes[self.owner[cell]]
        return None

    def city_of(self, cell: int | None) -> str | None:
        """cities.json id holding the cell — the district itself (districts are the banner cities)."""
        d = self.district_of(cell)
        return d if d in self.cities else None

    def state_of(self, cell: int | None) -> str | None:
        return self.district_of(cell)