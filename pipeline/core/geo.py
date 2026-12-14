"""Small, dependency-free geometry helpers.

Everything on the map lives in "map km": an equirectangular (plate carrée) projection centred on Hong Kong
(lon0 114.158°E, lat0 22.35°N — the geographic middle of the territory), x scaled by cos(lat0), shifted so the
top-left of the map is (0, 0) and y points *down* (like screen coordinates). Both the hex grid and the browser use
this space. Over a ~75 km territory the difference from a conformal projection is a few metres — far below the
500 m hex grid — so the simplest projection that keeps areas and shapes true is used (docs/HK_PLAN.md §2).

The main map frame is fixed here (not fitted to data at build time), so every source and builder can project
points before the `world` builder has run, and the frontend agrees with the pipeline. The frame covers the whole
of the 18 District Council districts (Home Affairs Department boundary file bounding box, rounded outwards to
whole km) plus a sea margin; neighbouring mainland coasts appear at the edges as foreign land.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass
from typing import IO, Iterable

R_EARTH_KM = 6371.0088

# --- Hong Kong map constants (docs/HK_PLAN.md §2; web/js reads them from world.json `projection`) --------------

HK_LON0 = 114.158  # central meridian (degrees E)
HK_LAT0 = 22.35    # latitude of origin (degrees N)
# Bounds of the HAD district-boundary file bbox (lon 113.817–114.502, lat 22.137–22.568) in raw equirect km
# (y up), rounded outwards to whole km. Fixed so the frame never moves.
HK_BOUNDS = (-36.0, -24.0, 36.0, 25.0)  # x0, y0, x1, y1
MAP_MARGIN_KM = 10.0  # sea margin on all four sides
MAP_WIDTH_KM = HK_BOUNDS[2] - HK_BOUNDS[0] + 2 * MAP_MARGIN_KM  # 92
MAP_HEIGHT_KM = HK_BOUNDS[3] - HK_BOUNDS[1] + 2 * MAP_MARGIN_KM  # 69


class Equirect:
    """Equirectangular projection on a sphere: x = R·cos(lat0)·Δλ, y = R·Δφ (both measured from the origin
    lat0/lon0). Output km, y up."""

    def __init__(self, lat0: float = HK_LAT0, lon0: float = HK_LON0):
        self.kx = R_EARTH_KM * math.cos(math.radians(lat0))
        self.ky = R_EARTH_KM
        self.lon0 = math.radians(lon0)
        self.lat0 = math.radians(lat0)

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        return self.kx * (math.radians(lon) - self.lon0), self.ky * (math.radians(lat) - self.lat0)

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        """Equirect km → (lon, lat)."""
        return math.degrees(self.lon0 + x / self.kx), math.degrees(self.lat0 + y / self.ky)


@dataclass
class MapProjection:
    """lon/lat → map km (origin top-left, y down). Serialised in _world / world.json as `projection`."""

    min_x: float
    max_y: float
    margin: float
    lon0: float = HK_LON0
    lat0: float = HK_LAT0

    def __post_init__(self):
        self._equirect = Equirect(self.lat0, self.lon0)

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        x, y = self._equirect(lon, lat)
        return x - self.min_x + self.margin, self.max_y - y + self.margin

    def inverse(self, x: float, y: float) -> tuple[float, float]:
        """map km → (lon, lat)."""
        return self._equirect.inverse(x + self.min_x - self.margin, self.max_y + self.margin - y)

    def to_dict(self) -> dict:
        return {"min_x": self.min_x, "max_y": self.max_y, "margin": self.margin,
                "lon0": self.lon0, "lat0": self.lat0}


def hk_projection() -> MapProjection:
    """The fixed main-map projection (same for every builder; the `world` builder stores it in _world)."""
    return MapProjection(HK_BOUNDS[0], HK_BOUNDS[3], MAP_MARGIN_KM)


# --- relief shading ------------------------------------------------------------------------------------------

HILLSHADE_AZIMUTH = 315.0  # sun from the north-west
HILLSHADE_ALTITUDE = 45.0  # degrees above the horizon


def hillshade(gx: float, gy: float) -> int:
    """Signed shading (−100..100) of a surface with gradient (gx, gy) in m/km (east, north).

    0 is level ground; the sun comes from the north-west at 45°, so a slope tilted up towards it is positive.
    Used by the terrain sources (per DTM sample) and averaged per hex by the world builder.
    """
    nx, ny, nz = -gx / 1000.0, -gy / 1000.0, 1.0  # surface normal for z = f(x, y)
    norm = math.sqrt(nx * nx + ny * ny + nz * nz)
    az, alt = math.radians(HILLSHADE_AZIMUTH), math.radians(HILLSHADE_ALTITUDE)
    lit = (nx * math.cos(alt) * math.sin(az) + ny * math.cos(alt) * math.cos(az) + nz * math.sin(alt)) / norm
    flat = math.sin(alt)  # a level surface's illumination: shading is measured from it, so plains stay neutral
    k = (lit - flat) / (1 - flat) if lit >= flat else (lit - flat) / flat
    return max(-100, min(100, round(100 * k)))


def thin_ring(ring: list, tol: float) -> list:
    """Drop vertices closer than `tol` (same units as the ring) to the last kept one; keep the ring closed.
    Rings that would fall under 4 points (small islands) are returned unchanged."""
    if len(ring) <= 4:
        return list(ring)
    out = [ring[0]]
    for p in ring[1:-1]:
        if abs(p[0] - out[-1][0]) >= tol or abs(p[1] - out[-1][1]) >= tol:
            out.append(p)
    out.append(ring[-1])
    return out if len(out) >= 4 else list(ring)


def ring_contains(ring: list[tuple[float, float]], x: float, y: float) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class Shape:
    """A (multi)polygon as a bag of rings; even-odd rule handles holes."""

    def __init__(self, rings: Iterable[list[tuple[float, float]]]):
        self.rings = [r for r in rings if len(r) >= 3]
        xs = [p[0] for r in self.rings for p in r] or [0]
        ys = [p[1] for r in self.rings for p in r] or [0]
        self.bbox = (min(xs), min(ys), max(xs), max(ys))

    def contains(self, x: float, y: float) -> bool:
        x0, y0, x1, y1 = self.bbox
        if x < x0 or x > x1 or y < y0 or y > y1:
            return False
        inside = False
        for r in self.rings:
            if ring_contains(r, x, y):
                inside = not inside
        return inside


class ShapeIndex:
    """Bucket shapes by coarse grid square so point lookups only test a few shapes."""

    def __init__(self, shapes: list[Shape], cell_km: float = 100.0):
        self.shapes = shapes
        self.cell = cell_km
        self.buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
        for k, s in enumerate(shapes):
            x0, y0, x1, y1 = s.bbox
            for gx in range(int(x0 // cell_km), int(x1 // cell_km) + 1):
                for gy in range(int(y0 // cell_km), int(y1 // cell_km) + 1):
                    self.buckets[(gx, gy)].append(k)

    def locate(self, x: float, y: float) -> int:
        for k in self.buckets.get((int(x // self.cell), int(y // self.cell)), ()):
            if self.shapes[k].contains(x, y):
                return k
        return -1


# --- file formats -----------------------------------------------------------


def geojson_rings(geom: dict) -> list[list[tuple[float, float]]]:
    t, c = geom["type"], geom["coordinates"]
    polys = [c] if t == "Polygon" else c if t == "MultiPolygon" else []
    return [[(round(x, 5), round(y, 5)) for x, y, *_ in ring] for poly in polys for ring in poly]


def geojson_lines(geom: dict) -> list[list[tuple[float, float]]]:
    t, c = geom["type"], geom["coordinates"]
    lines = [c] if t == "LineString" else c if t == "MultiLineString" else []
    return [[(round(x, 5), round(y, 5)) for x, y, *_ in line] for line in lines]


def load_geojson(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["features"]


def bbox_intersects(points: Iterable[tuple[float, float]], bbox: tuple[float, float, float, float]) -> bool:
    x0, y0, x1, y1 = bbox
    return any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in points)


def polygon_area_km2(rings: list[list[tuple[float, float]]]) -> float:
    """Planar (shoelace) area of a ring bag in km². Rings are summed with their *signed* area, so a hole
    wound opposite to its outer ring (the GeoJSON/RFC 7946 convention) subtracts; the result is the
    absolute total. Rings all wound the same way would add — wind holes in reverse, as RFC 7946 requires."""
    def signed_area(ring):
        s = 0.0
        for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
            s += x0 * y1 - x1 * y0
        return s / 2.0
    return abs(sum(signed_area(r) for r in rings if len(r) >= 3))