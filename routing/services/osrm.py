"""OSRM public routing client — ideally one call per API request."""

from __future__ import annotations

from typing import Any

import requests
from django.conf import settings


class RoutingError(Exception):
    pass


def fetch_route(start_lat: float, start_lon: float, end_lat: float, end_lon: float) -> dict[str, Any]:
    """
    Fetch a driving route from OSRM.

    Uses the public demo server by default (free, no API key).
    Returns GeoJSON geometry, distance (meters), and duration (seconds).
    """
    base = settings.OSRM_BASE_URL.rstrip("/")
    # OSRM expects lon,lat
    coords = f"{start_lon},{start_lat};{end_lon},{end_lat}"
    url = f"{base}/route/v1/driving/{coords}"
    params = {
        "overview": "full",
        "geometries": "geojson",
        "steps": "false",
    }

    try:
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise RoutingError(f"OSRM routing request failed: {exc}") from exc

    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise RoutingError(f"OSRM could not find a route: {payload.get('code', 'unknown')}")

    route = payload["routes"][0]
    geometry = route["geometry"]  # GeoJSON LineString, coordinates are [lon, lat]
    distance_m = float(route["distance"])
    duration_s = float(route["duration"])

    return {
        "geometry": geometry,
        "distance_meters": distance_m,
        "distance_miles": distance_m / 1609.344,
        "duration_seconds": duration_s,
        "external_call": True,
    }
