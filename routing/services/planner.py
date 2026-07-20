"""Orchestrates geocoding (cached), one OSRM call, and fuel optimization."""

from __future__ import annotations

from typing import Any

from django.conf import settings

from routing.models import FuelStation
from routing.services.fuel_optimizer import FuelPlanError, plan_fuel_stops
from routing.services.geo import (
    bounding_box,
    downsample_route,
    project_station_onto_route,
    route_cumulative_miles,
)
from routing.services.geocoding import GeocodeError, geocode_location
from routing.services.osrm import RoutingError, fetch_route


class PlanError(Exception):
    pass


def _stations_near_route(coords: list[list[float]], corridor_miles: float) -> list[dict[str, Any]]:
    cumulative = route_cumulative_miles(coords)
    # Match against a downsampled polyline for speed; full geometry is still returned to clients.
    match_coords, match_cum = downsample_route(coords, cumulative, step_miles=3.0)
    min_lat, max_lat, min_lon, max_lon = bounding_box(match_coords, pad_degrees=corridor_miles / 45.0)

    candidates = FuelStation.objects.filter(
        latitude__gte=min_lat,
        latitude__lte=max_lat,
        longitude__gte=min_lon,
        longitude__lte=max_lon,
    ).only(
        "opis_id",
        "name",
        "address",
        "city",
        "state",
        "retail_price",
        "latitude",
        "longitude",
    )

    # Keep the cheapest row per approximate location (CSV has duplicate price rows).
    best_by_key: dict[tuple, dict[str, Any]] = {}
    for station in candidates.iterator(chunk_size=1000):
        along = project_station_onto_route(
            station.latitude,
            station.longitude,
            match_coords,
            match_cum,
            max_distance_miles=corridor_miles,
        )
        if along is None:
            continue
        key = (station.opis_id, round(station.latitude, 3), round(station.longitude, 3))
        price = float(station.retail_price)
        existing = best_by_key.get(key)
        if existing and existing["retail_price"] <= price:
            continue
        best_by_key[key] = {
            "opis_id": station.opis_id,
            "name": station.name,
            "address": station.address,
            "city": station.city,
            "state": station.state,
            "retail_price": price,
            "latitude": station.latitude,
            "longitude": station.longitude,
            "distance_along_route_miles": along,
        }

    return sorted(best_by_key.values(), key=lambda s: s["distance_along_route_miles"])


def build_route_plan(start: str, finish: str) -> dict[str, Any]:
    external_calls = 0

    try:
        start_geo = geocode_location(start)
        finish_geo = geocode_location(finish)
    except GeocodeError as exc:
        raise PlanError(str(exc)) from exc

    if start_geo.get("external_call"):
        external_calls += 1
    if finish_geo.get("external_call"):
        external_calls += 1

    try:
        route = fetch_route(
            start_geo["latitude"],
            start_geo["longitude"],
            finish_geo["latitude"],
            finish_geo["longitude"],
        )
    except RoutingError as exc:
        raise PlanError(str(exc)) from exc

    if route.get("external_call"):
        external_calls += 1

    coords = route["geometry"]["coordinates"]
    corridor = getattr(settings, "FUEL_CORRIDOR_MILES", 8.0)
    nearby = _stations_near_route(coords, corridor_miles=corridor)

    try:
        fuel_plan = plan_fuel_stops(
            nearby,
            total_distance_miles=route["distance_miles"],
            max_range_miles=getattr(settings, "VEHICLE_MAX_RANGE_MILES", 500.0),
            mpg=getattr(settings, "VEHICLE_MPG", 10.0),
        )
    except FuelPlanError as exc:
        raise PlanError(str(exc)) from exc

    # Leaflet-friendly map deep link (no API key) + GeoJSON for clients.
    stops = fuel_plan["fuel_stops"]
    map_url = (
        "https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route="
        f"{start_geo['latitude']}%3B{start_geo['longitude']}%3B"
        f"{finish_geo['latitude']}%3B{finish_geo['longitude']}"
    )

    return {
        "start": {
            "query": start,
            "latitude": start_geo["latitude"],
            "longitude": start_geo["longitude"],
            "display_name": start_geo["display_name"],
        },
        "finish": {
            "query": finish,
            "latitude": finish_geo["latitude"],
            "longitude": finish_geo["longitude"],
            "display_name": finish_geo["display_name"],
        },
        "route": {
            "distance_miles": round(route["distance_miles"], 2),
            "duration_minutes": round(route["duration_seconds"] / 60.0, 1),
            "geometry": route["geometry"],
            "map_url": map_url,
        },
        "vehicle": {
            "max_range_miles": getattr(settings, "VEHICLE_MAX_RANGE_MILES", 500.0),
            "mpg": getattr(settings, "VEHICLE_MPG", 10.0),
        },
        "fuel_stops": stops,
        "total_fuel_cost_usd": fuel_plan["total_fuel_cost_usd"],
        "total_gallons_purchased": fuel_plan["total_gallons_purchased"],
        "gallons_needed_for_trip": fuel_plan["gallons_needed_for_trip"],
        "stations_considered": len(nearby),
        "external_api_calls": external_calls,
        "notes": [
            fuel_plan["note"],
            "Routing via OSRM (OpenStreetMap). Geocoding via Nominatim (cached).",
            f"Fuel stops are truck stops within ~{corridor:g} miles of the route corridor.",
        ],
    }
