"""Load truck-stop fuel prices and approximate coordinates into the database."""

from __future__ import annotations

import csv
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from routing.models import FuelStation

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
    "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
    "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
}


class Command(BaseCommand):
    help = "Import fuel stations from CSV and geocode via US city centroids."

    def add_arguments(self, parser):
        parser.add_argument(
            "--fuel-csv",
            default=str(settings.BASE_DIR / "data" / "fuel-prices-for-be-assessment.csv"),
        )
        parser.add_argument(
            "--cities-csv",
            default=str(settings.BASE_DIR / "data" / "us_cities.csv"),
        )

    def handle(self, *args, **options):
        fuel_path = Path(options["fuel_csv"])
        cities_path = Path(options["cities_csv"])

        if not fuel_path.exists():
            self.stderr.write(self.style.ERROR(f"Fuel CSV not found: {fuel_path}"))
            return
        if not cities_path.exists():
            self.stderr.write(self.style.ERROR(f"Cities CSV not found: {cities_path}"))
            return

        city_coords = self._load_city_coords(cities_path)
        self.stdout.write(f"Loaded {len(city_coords)} US city coordinates")

        # Deduplicate CSV rows: keep the lowest retail price per OPIS ID + address.
        best_rows: dict[tuple, dict] = {}
        skipped_non_us = 0
        skipped_no_geo = 0
        skipped_bad_price = 0

        with fuel_path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                state = row["State"].strip().upper()
                if state not in US_STATES:
                    skipped_non_us += 1
                    continue

                city = row["City"].strip()
                coords = city_coords.get((city.lower(), state))
                if not coords:
                    skipped_no_geo += 1
                    continue

                try:
                    price = Decimal(row["Retail Price"].strip())
                except (InvalidOperation, KeyError):
                    skipped_bad_price += 1
                    continue

                key = (
                    int(row["OPIS Truckstop ID"]),
                    row["Truckstop Name"].strip(),
                    row["Address"].strip(),
                    city.lower(),
                    state,
                )
                existing = best_rows.get(key)
                if existing and existing["retail_price"] <= price:
                    continue

                best_rows[key] = {
                    "opis_id": int(row["OPIS Truckstop ID"]),
                    "name": row["Truckstop Name"].strip(),
                    "address": row["Address"].strip(),
                    "city": city,
                    "state": state,
                    "rack_id": int(row["Rack ID"]) if row.get("Rack ID", "").strip().isdigit() else None,
                    "retail_price": price,
                    "latitude": coords[0],
                    "longitude": coords[1],
                }

        stations = list(best_rows.values())
        self.stdout.write(f"Prepared {len(stations)} stations for import")

        with transaction.atomic():
            FuelStation.objects.all().delete()
            FuelStation.objects.bulk_create(
                [FuelStation(**row) for row in stations],
                batch_size=500,
            )

        by_state = defaultdict(int)
        for row in stations:
            by_state[row["state"]] += 1

        self.stdout.write(self.style.SUCCESS(f"Imported {len(stations)} fuel stations"))
        self.stdout.write(
            f"Skipped non-US={skipped_non_us}, no geocode={skipped_no_geo}, bad price={skipped_bad_price}"
        )
        top = sorted(by_state.items(), key=lambda kv: -kv[1])[:8]
        self.stdout.write("Top states: " + ", ".join(f"{s}:{n}" for s, n in top))

    def _load_city_coords(self, path: Path) -> dict[tuple[str, str], tuple[float, float]]:
        coords: dict[tuple[str, str], tuple[float, float]] = {}
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                key = (row["CITY"].strip().lower(), row["STATE_CODE"].strip().upper())
                # Prefer first occurrence; dataset is generally unique enough.
                if key not in coords:
                    coords[key] = (float(row["LATITUDE"]), float(row["LONGITUDE"]))
        return coords
