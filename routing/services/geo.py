"""Geometry helpers for route/station matching."""

from __future__ import annotations

import math
from typing import Iterable, Sequence


EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    rlat1, rlon1, rlat2, rlon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    dlat = rlat2 - rlat1
    dlon = rlon2 - rlon1
    a = math.sin(dlat / 2) ** 2 + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def route_cumulative_miles(coords: Sequence[Sequence[float]]) -> list[float]:
    """coords are [lon, lat] (GeoJSON order). Returns cumulative miles at each vertex."""
    if not coords:
        return []
    miles = [0.0]
    total = 0.0
    for i in range(1, len(coords)):
        lon1, lat1 = coords[i - 1]
        lon2, lat2 = coords[i]
        total += haversine_miles(lat1, lon1, lat2, lon2)
        miles.append(total)
    return miles


def point_to_segment_miles(
    plat: float,
    plon: float,
    alat: float,
    alon: float,
    blat: float,
    blon: float,
) -> tuple[float, float]:
    """
    Approximate distance from point P to segment AB in miles, plus fraction t along AB.
    Uses local equirectangular projection (fine for short US highway segments).
    """
    lat_ref = math.radians((alat + blat + plat) / 3.0)
    x_a = math.radians(alon) * math.cos(lat_ref) * EARTH_RADIUS_MILES
    y_a = math.radians(alat) * EARTH_RADIUS_MILES
    x_b = math.radians(blon) * math.cos(lat_ref) * EARTH_RADIUS_MILES
    y_b = math.radians(blat) * EARTH_RADIUS_MILES
    x_p = math.radians(plon) * math.cos(lat_ref) * EARTH_RADIUS_MILES
    y_p = math.radians(plat) * EARTH_RADIUS_MILES

    dx = x_b - x_a
    dy = y_b - y_a
    if dx == 0 and dy == 0:
        return math.hypot(x_p - x_a, y_p - y_a), 0.0

    t = ((x_p - x_a) * dx + (y_p - y_a) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    x_proj = x_a + t * dx
    y_proj = y_a + t * dy
    return math.hypot(x_p - x_proj, y_p - y_proj), t


def downsample_route(
    coords: Sequence[Sequence[float]],
    cumulative: Sequence[float],
    step_miles: float = 2.0,
) -> tuple[list[list[float]], list[float]]:
    """Keep route vertices roughly every step_miles for faster corridor matching."""
    if not coords:
        return [], []
    kept_coords = [list(coords[0])]
    kept_cum = [cumulative[0]]
    last = 0.0
    for i in range(1, len(coords)):
        if cumulative[i] - last >= step_miles or i == len(coords) - 1:
            kept_coords.append(list(coords[i]))
            kept_cum.append(cumulative[i])
            last = cumulative[i]
    return kept_coords, kept_cum


def project_station_onto_route(
    station_lat: float,
    station_lon: float,
    coords: Sequence[Sequence[float]],
    cumulative: Sequence[float],
    max_distance_miles: float,
) -> float | None:
    """
    Return distance-along-route (miles) if station is within max_distance_miles of the route.
    Samples nearby segments using a coarse bounding-box prefilter.
    """
    best_dist = float("inf")
    best_along = None

    # Degree padding roughly covering the corridor (+ a little slack).
    pad = max_distance_miles / 45.0

    for i in range(1, len(coords)):
        lon1, lat1 = coords[i - 1]
        lon2, lat2 = coords[i]
        min_lat = min(lat1, lat2) - pad
        max_lat = max(lat1, lat2) + pad
        min_lon = min(lon1, lon2) - pad
        max_lon = max(lon1, lon2) + pad
        if not (min_lat <= station_lat <= max_lat and min_lon <= station_lon <= max_lon):
            continue

        dist, t = point_to_segment_miles(station_lat, station_lon, lat1, lon1, lat2, lon2)
        if dist < best_dist:
            best_dist = dist
            seg_len = cumulative[i] - cumulative[i - 1]
            best_along = cumulative[i - 1] + t * seg_len

    if best_along is None or best_dist > max_distance_miles:
        return None
    return best_along


def bounding_box(coords: Iterable[Sequence[float]], pad_degrees: float = 0.35) -> tuple[float, float, float, float]:
    """Return (min_lat, max_lat, min_lon, max_lon) with padding."""
    lats = [c[1] for c in coords]
    lons = [c[0] for c in coords]
    return (
        min(lats) - pad_degrees,
        max(lats) + pad_degrees,
        min(lons) - pad_degrees,
        max(lons) + pad_degrees,
    )
