"""
Cost-optimal fuel stop planner.

Assumptions (stated in API response):
- Vehicle range: 500 miles
- Fuel economy: 10 mpg  => 50 gallon tank
- Start with a FULL tank (initial fuel cost = $0)
- Buy fuel only at truck stops from the provided price list that lie near the route
- Minimize dollars spent while never exceeding range
"""

from __future__ import annotations

from typing import Any


class FuelPlanError(Exception):
    pass


def plan_fuel_stops(
    stations: list[dict[str, Any]],
    total_distance_miles: float,
    max_range_miles: float = 500.0,
    mpg: float = 10.0,
) -> dict[str, Any]:
    """
    Greedy optimal refueling while at a station (or departing the origin):

    - If a cheaper station exists within one full tank, buy just enough to reach
      the nearest cheaper station.
    - Otherwise fill as needed to finish, or fill completely and drive to the
      cheapest station within range.
    """
    if total_distance_miles <= 0:
        raise FuelPlanError("Route distance must be positive")

    stations = sorted(
        [s for s in stations if 0 < s["distance_along_route_miles"] < total_distance_miles],
        key=lambda s: s["distance_along_route_miles"],
    )

    if total_distance_miles <= max_range_miles:
        return {
            "fuel_stops": [],
            "total_fuel_cost_usd": 0.0,
            "total_gallons_purchased": 0.0,
            "gallons_needed_for_trip": round(total_distance_miles / mpg, 3),
            "assumed_start_fuel_miles": max_range_miles,
            "note": "Trip is within the starting full tank; no fuel purchase required.",
        }

    pos = 0.0
    fuel = max_range_miles
    stops: list[dict[str, Any]] = []
    total_cost = 0.0
    gallons_purchased_total = 0.0

    def stations_within(from_pos: float, range_miles: float) -> list[dict[str, Any]]:
        limit = from_pos + range_miles
        return [s for s in stations if from_pos < s["distance_along_route_miles"] <= limit]

    def buy(station: dict[str, Any], gallons: float) -> None:
        nonlocal total_cost, gallons_purchased_total, fuel
        if gallons <= 1e-9:
            return
        cost = gallons * float(station["retail_price"])
        total_cost += cost
        gallons_purchased_total += gallons
        fuel += gallons * mpg
        # Cap at tank capacity (floating point safety).
        fuel = min(fuel, max_range_miles)
        stops.append(
            {
                "opis_id": station["opis_id"],
                "name": station["name"],
                "address": station["address"],
                "city": station["city"],
                "state": station["state"],
                "latitude": station["latitude"],
                "longitude": station["longitude"],
                "retail_price": round(float(station["retail_price"]), 5),
                "distance_along_route_miles": round(station["distance_along_route_miles"], 2),
                "gallons_purchased": round(gallons, 3),
                "cost_usd": round(cost, 2),
            }
        )

    def drive_to(target_mile: float) -> None:
        nonlocal pos, fuel
        travel = target_mile - pos
        if travel > fuel + 1e-6:
            raise FuelPlanError(
                f"Cannot drive from mile {pos:.1f} to {target_mile:.1f} with {fuel:.1f} mi fuel."
            )
        fuel -= travel
        pos = target_mile

    # Depart origin on a free full tank: first stop is the cheapest station in range.
    first_candidates = stations_within(pos, fuel)
    if not first_candidates:
        raise FuelPlanError(
            "Cannot complete route: no fuel station within the starting 500-mile range."
        )
    current = min(
        first_candidates,
        key=lambda s: (float(s["retail_price"]), s["distance_along_route_miles"]),
    )
    drive_to(current["distance_along_route_miles"])

    # Refuel decisions while stopped at `current`.
    while pos + fuel < total_distance_miles - 1e-6:
        price_here = float(current["retail_price"])
        within_full = stations_within(pos, max_range_miles)
        cheaper = [s for s in within_full if float(s["retail_price"]) < price_here]

        # Can finish after topping up as needed?
        if pos + max_range_miles >= total_distance_miles and not cheaper:
            need_miles = total_distance_miles - pos - fuel
            buy(current, max(0.0, need_miles) / mpg)
            break

        if cheaper:
            target = min(cheaper, key=lambda s: s["distance_along_route_miles"])
            need_miles = target["distance_along_route_miles"] - pos - fuel
            buy(current, max(0.0, need_miles) / mpg)
            drive_to(target["distance_along_route_miles"])
            current = target
            continue

        # No cheaper station within a full tank — fill up completely.
        buy(current, (max_range_miles - fuel) / mpg)
        fuel = max_range_miles

        if pos + fuel >= total_distance_miles - 1e-6:
            break

        next_candidates = stations_within(pos, fuel)
        if not next_candidates:
            raise FuelPlanError(
                f"Cannot complete route: after filling at mile {pos:.1f}, "
                f"no station is reachable before the destination ({total_distance_miles:.1f} mi)."
            )
        target = min(
            next_candidates,
            key=lambda s: (float(s["retail_price"]), s["distance_along_route_miles"]),
        )
        drive_to(target["distance_along_route_miles"])
        current = target

    return {
        "fuel_stops": stops,
        "total_fuel_cost_usd": round(total_cost, 2),
        "total_gallons_purchased": round(gallons_purchased_total, 3),
        "gallons_needed_for_trip": round(total_distance_miles / mpg, 3),
        "assumed_start_fuel_miles": max_range_miles,
        "note": (
            "Starts with a full tank (cost $0). Purchases cover fuel needed beyond "
            "the initial tank, bought at cost-optimal stops along the route."
        ),
    }
