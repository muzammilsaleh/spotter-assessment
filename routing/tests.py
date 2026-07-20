from django.test import SimpleTestCase

from routing.services.fuel_optimizer import FuelPlanError, plan_fuel_stops


def _station(mile: float, price: float, opis_id: int = 1) -> dict:
    return {
        "opis_id": opis_id,
        "name": f"Stop {opis_id}",
        "address": "Exit 1",
        "city": "Testville",
        "state": "TX",
        "retail_price": price,
        "latitude": 32.0,
        "longitude": -97.0,
        "distance_along_route_miles": mile,
    }


class FuelOptimizerTests(SimpleTestCase):
    def test_short_trip_needs_no_purchase(self):
        result = plan_fuel_stops([_station(100, 3.0)], total_distance_miles=200)
        self.assertEqual(result["fuel_stops"], [])
        self.assertEqual(result["total_fuel_cost_usd"], 0.0)

    def test_prefers_cheaper_station(self):
        stations = [
            _station(100, 4.0, 1),
            _station(200, 2.5, 2),
            _station(400, 3.5, 3),
        ]
        result = plan_fuel_stops(stations, total_distance_miles=700, max_range_miles=500, mpg=10)
        self.assertGreater(result["total_fuel_cost_usd"], 0)
        prices_used = [s["retail_price"] for s in result["fuel_stops"]]
        self.assertIn(2.5, prices_used)

    def test_impossible_gap_raises(self):
        stations = [_station(100, 3.0, 1)]
        with self.assertRaises(FuelPlanError):
            plan_fuel_stops(stations, total_distance_miles=1200, max_range_miles=500)
