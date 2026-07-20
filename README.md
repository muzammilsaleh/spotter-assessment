# Fuel Route Planner

Django API that plans a USA driving route and recommends cost-effective fuel stops using the supplied fuel-price data.

## Setup

Requirements: Python 3.12+ and internet access for OSRM/Nominatim routing and geocoding.

```bash
python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python manage.py migrate
python manage.py load_fuel_stations
python manage.py runserver
```

Open the map at `http://127.0.0.1:8000/map/`.

## API

`GET` or `POST` `/api/route/`

Required inputs:

- `start`: USA city/address or `lat,lon`
- `finish`: USA city/address or `lat,lon`

Example GET request:

```text
http://127.0.0.1:8000/api/route/?start=Chicago,%20IL&finish=Dallas,%20TX
```

Example POST body:

```json
{
  "start": "41.8781,-87.6298",
  "finish": "32.7767,-96.7970"
}
```

The response includes:

- Route distance, duration, and GeoJSON geometry
- Recommended fuel stops and prices
- Gallons purchased and cost per stop
- Total fuel cost
- An interactive map URL

## Assumptions and data

- Vehicle range: 500 miles
- Fuel economy: 10 MPG
- Vehicle starts with a full tank
- Fuel data: `data/fuel-prices-for-be-assessment.csv`
- City coordinates: `data/us_cities.csv`

OSRM provides driving routes and Nominatim geocodes place names. Coordinate inputs avoid geocoding calls; geocoded locations are cached in SQLite.

## Tests

```bash
python manage.py test routing
```
