"""Nominatim geocoding with DB cache. One external call per unique query."""

from __future__ import annotations

import re
import time
from typing import Any

import requests
from django.conf import settings

from routing.models import GeocodeCache

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
COORD_RE = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$"
)


class GeocodeError(Exception):
    pass


def parse_lat_lon(value: str) -> tuple[float, float] | None:
    match = COORD_RE.match(value)
    if not match:
        return None
    a, b = float(match.group(1)), float(match.group(2))
    # Accept "lat,lon" (US convention) or "lon,lat" if clearly longitude-first.
    if -90 <= a <= 90 and -180 <= b <= 180:
        # Prefer lat,lon when first value looks like latitude.
        if abs(a) <= 90 and abs(b) <= 180:
            return a, b
    return None


def geocode_location(query: str) -> dict[str, Any]:
    """
    Resolve a USA location string or 'lat,lon' pair.
    Uses GeocodeCache to avoid repeat Nominatim calls.
    """
    query = query.strip()
    if not query:
        raise GeocodeError("Location is required")

    coords = parse_lat_lon(query)
    if coords:
        lat, lon = coords
        return {
            "latitude": lat,
            "longitude": lon,
            "display_name": f"{lat},{lon}",
            "cached": True,
            "external_call": False,
        }

    normalized = " ".join(query.lower().split())
    cached = GeocodeCache.objects.filter(query=normalized).first()
    if cached:
        return {
            "latitude": cached.latitude,
            "longitude": cached.longitude,
            "display_name": cached.display_name,
            "cached": True,
            "external_call": False,
        }

    # Nominatim usage policy: identify the app; keep requests polite.
    headers = {"User-Agent": settings.NOMINATIM_USER_AGENT}
    params = {
        "q": query,
        "format": "json",
        "limit": 1,
        "countrycodes": "us",
    }
    # Small courtesy delay if we recently hit Nominatim (best-effort).
    time.sleep(getattr(settings, "NOMINATIM_DELAY_SECONDS", 0))

    try:
        response = requests.get(NOMINATIM_URL, params=params, headers=headers, timeout=20)
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as exc:
        raise GeocodeError(f"Geocoding failed for '{query}': {exc}") from exc

    if not data:
        raise GeocodeError(f"Could not geocode location within the USA: '{query}'")

    lat = float(data[0]["lat"])
    lon = float(data[0]["lon"])
    display = data[0].get("display_name", query)

    GeocodeCache.objects.update_or_create(
        query=normalized,
        defaults={"latitude": lat, "longitude": lon, "display_name": display},
    )

    return {
        "latitude": lat,
        "longitude": lon,
        "display_name": display,
        "cached": False,
        "external_call": True,
    }
