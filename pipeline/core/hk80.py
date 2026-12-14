"""Hong Kong 1980 Grid (EPSG:2326) ↔ WGS 84, standard library only.

Lands Department products (the 5 m Digital Terrain Model, the i-Series maps) are in the Hong Kong 1980
Grid: a Transverse Mercator projection on the International 1924 ellipsoid, heights above the Hong Kong
Principal Datum. The map, like every other source in this pipeline, is WGS 84 lon/lat, so DTM cells have to
be transformed: TM inverse → geocentric (HK80) → 7-parameter Helmert → geocentric (WGS 84) → geodetic.

Parameters are the EPSG/PROJ set for "Hong Kong 1980 to WGS 84 (1)" (accuracy ~1 m), the transformation
Lands Department surveyors use. Verified in tests against pyproj to < 0.01 m over the map frame.

The DTM heights are HKPD, not EGM96; the two differ by a couple of metres, which is far below the model's
own ±5 m accuracy and irrelevant at a 500 m hex, so heights are passed through unchanged.
"""

from __future__ import annotations

import math

# --- Hong Kong 1980 Grid (EPSG:2326) -------------------------------------------------------------------------
A_HK80 = 6378388.0  # International 1924 semi-major axis
INV_F_HK80 = 297.0
E2_HK80 = 2 / INV_F_HK80 - 1 / INV_F_HK80**2
LAT0 = math.radians(22.3121333333333)  # latitude of natural origin
LON0 = math.radians(114.178555555556)  # central meridian
K0 = 1.0
FE = 836694.05  # false easting
FN = 819069.80  # false northing

# --- Helmert: Hong Kong 1980 → WGS 84 (1), coordinate-frame convention ---------------------------------------
TX, TY, TZ = -162.619, -276.959, -161.764  # metres
RX = math.radians(-0.067753 / 3600)
RY = math.radians(2.243648 / 3600)
RZ = math.radians(1.158828 / 3600)
SCALE = -1.094246e-6  # scale difference (ppm)

A_WGS84 = 6378137.0
INV_F_WGS84 = 298.257223563
E2_WGS84 = 2 / INV_F_WGS84 - 1 / INV_F_WGS84**2


def _meridian_arc(lat: float, a: float, e2: float) -> float:
    """Meridian distance from the equator (Snyder 3-21)."""
    return a * (
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * lat
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * lat)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * lat)
        - (35 * e2**3 / 3072) * math.sin(6 * lat)
    )


M0 = _meridian_arc(LAT0, A_HK80, E2_HK80)


def grid_to_hk80_lonlat(easting: float, northing: float) -> tuple[float, float]:
    """HK80 grid metres → (lon, lat) in degrees on the HK80 datum (Snyder inverse TM, 1e-9° here)."""
    m = M0 + (northing - FN) / K0
    mu = m / (A_HK80 * (1 - E2_HK80 / 4 - 3 * E2_HK80**2 / 64 - 5 * E2_HK80**3 / 256))
    e1 = (1 - math.sqrt(1 - E2_HK80)) / (1 + math.sqrt(1 - E2_HK80))
    j1 = 3 * e1 / 2 - 27 * e1**3 / 32
    j2 = 21 * e1**2 / 16 - 55 * e1**4 / 32
    j3 = 151 * e1**3 / 96
    j4 = 1097 * e1**4 / 512
    fp = mu + j1 * math.sin(2 * mu) + j2 * math.sin(4 * mu) + j3 * math.sin(6 * mu) + j4 * math.sin(8 * mu)
    sin_fp, cos_fp = math.sin(fp), math.cos(fp)
    tan_fp = math.tan(fp)
    c1 = E2_HK80 * cos_fp**2 / (1 - E2_HK80)
    t1 = tan_fp**2
    r1 = A_HK80 * (1 - E2_HK80) / (1 - E2_HK80 * sin_fp**2) ** 1.5
    n1 = A_HK80 / math.sqrt(1 - E2_HK80 * sin_fp**2)
    d = (easting - FE) / (n1 * K0)
    lat = fp - (n1 * tan_fp / r1) * (
        d**2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * E2_HK80) * d**4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * E2_HK80 - 3 * c1**2) * d**6 / 720
    )
    lon = LON0 + (
        d
        - (1 + 2 * t1 + c1) * d**3 / 6
        + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * E2_HK80 + 24 * t1**2) * d**5 / 120
    ) / cos_fp
    return math.degrees(lon), math.degrees(lat)


def hk80_lonlat_to_grid(lon: float, lat: float) -> tuple[float, float]:
    """(lon, lat) on the HK80 datum → grid metres (Snyder forward TM)."""
    lon, lat = math.radians(lon), math.radians(lat)
    sin_lat, cos_lat, tan_lat = math.sin(lat), math.cos(lat), math.tan(lat)
    n = A_HK80 / math.sqrt(1 - E2_HK80 * sin_lat**2)
    t = tan_lat**2
    c = (E2_HK80 / (1 - E2_HK80)) * cos_lat**2
    a = (lon - LON0) * cos_lat
    m = _meridian_arc(lat, A_HK80, E2_HK80)
    easting = FE + K0 * n * (
        a + (1 - t + c) * a**3 / 6 + (5 - 18 * t + t**2 + 72 * c - 58 * (E2_HK80 / (1 - E2_HK80))) * a**5 / 120
    )
    northing = FN + K0 * (
        m - M0 + n * tan_lat * (
            a**2 / 2
            + (5 - t + 9 * c + 4 * c**2) * a**4 / 24
            + (61 - 58 * t + t**2 + 600 * c - 330 * (E2_HK80 / (1 - E2_HK80))) * a**6 / 720
        )
    )
    return easting, northing


def _geodetic_to_ecef(lon: float, lat: float, a: float, e2: float) -> tuple[float, float, float]:
    lon, lat = math.radians(lon), math.radians(lat)
    n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    return (
        n * math.cos(lat) * math.cos(lon),
        n * math.cos(lat) * math.sin(lon),
        n * (1 - e2) * math.sin(lat),
    )


def _ecef_to_geodetic(x: float, y: float, z: float, a: float, e2: float) -> tuple[float, float]:
    lon = math.atan2(y, x)
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(6):
        n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        lat = math.atan2(z + e2 * n * math.sin(lat), p)
    return math.degrees(lon), math.degrees(lat)


def _helmert_hk80_to_wgs84(x: float, y: float, z: float) -> tuple[float, float, float]:
    """EPSG 9607 (coordinate-frame) rotation, as PROJ applies it for Hong Kong 1980 → WGS 84 (1)."""
    c = 1 + SCALE
    return (
        TX + c * (x + RZ * y - RY * z),
        TY + c * (-RZ * x + y + RX * z),
        TZ + c * (RY * x - RX * y + z),
    )


def _helmert_wgs84_to_hk80(x: float, y: float, z: float) -> tuple[float, float, float]:
    """Inverse of the above: undo the shift and rotation by small-angle inversion."""
    c = 1 + SCALE
    x, y, z = (x - TX) / c, (y - TY) / c, (z - TZ) / c
    return (
        x - RZ * y + RY * z,
        RZ * x + y - RX * z,
        -RY * x + RX * y + z,
    )


def hk80_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    """HK80 grid metres (as used by Lands Department rasters) → WGS 84 (lon, lat) in degrees."""
    lon, lat = grid_to_hk80_lonlat(easting, northing)
    x, y, z = _geodetic_to_ecef(lon, lat, A_HK80, E2_HK80)
    x, y, z = _helmert_hk80_to_wgs84(x, y, z)
    return _ecef_to_geodetic(x, y, z, A_WGS84, E2_WGS84)


def wgs84_to_hk80(lon: float, lat: float) -> tuple[float, float]:
    """WGS 84 (lon, lat) degrees → HK80 grid metres (easting, northing)."""
    x, y, z = _geodetic_to_ecef(lon, lat, A_WGS84, E2_WGS84)
    x, y, z = _helmert_wgs84_to_hk80(x, y, z)
    lon_hk, lat_hk = _ecef_to_geodetic(x, y, z, A_HK80, E2_HK80)
    return hk80_lonlat_to_grid(lon_hk, lat_hk)
