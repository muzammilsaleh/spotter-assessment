# Fuel Route Planner — Project Guide

This document explains what the project does, how to set it up, how to run it, and how to test the API with Postman.

---

## 1. What this project is

A **Django REST API** that plans a driving route between two locations in the USA and recommends **cost-optimal fuel stops** along that route.

### Requirements covered

| Requirement | How it is handled |
|-------------|-------------------|
| Start + finish locations in the USA | Accepts city/address or `lat,lon` |
| Map of the route | Returns GeoJSON + interactive Leaflet map at `/map/` |
| Optimal fuel stops | Greedy cost-minimizing algorithm using truck-stop prices |
| Max range 500 miles | Vehicle cannot travel more than 500 miles without fueling |
| Multiple fuel stops | Shown when the trip is longer than one tank |
| Total money spent on fuel | Calculated at 10 miles per gallon |
| Fuel prices from CSV | Loaded from `fuel-prices-for-be-assessment.csv` |
| Latest stable Django | Django **6.0.7** |
| Fast responses | Stations pre-loaded in DB; geocoding cached |
| Few map/routing API calls | Ideally **1** OSRM call; up to **2** Nominatim calls if place names are used |

### Free APIs used

1. **OSRM** (`https://router.project-osrm.org`) — route geometry and distance (no API key)
2. **Nominatim** (OpenStreetMap) — convert place names to coordinates (cached after first use)
3. **OpenStreetMap + Leaflet** — interactive map UI (no API key)

---

## 2. How the system works (high level)

```
Client (Postman / browser)
        │
        ▼
  GET/POST /api/route/?start=...&finish=...
        │
        ├─ Geocode start/finish (Nominatim, only if not lat,lon; cached in DB)
        ├─ Fetch driving route once (OSRM)
        ├─ Find truck stops near the route (local SQLite DB)
        ├─ Pick cost-optimal fuel stops (500 mi range, 10 mpg)
        └─ Return JSON: route map data + stops + total fuel cost
```

### Assumptions

- Vehicle starts with a **full tank** (initial fuel cost = $0)
- Fuel economy = **10 mpg** → 50 gallon tank for a 500 mile range
- Fuel is purchased only at truck stops from the provided CSV that lie near the route
- Station coordinates are approximated from US city centroids at import time (keeps the API fast)

---

## 3. Project structure

```
work/
├── config/                 # Django project settings & root URLs
├── routing/                # Main app
│   ├── models.py           # FuelStation, GeocodeCache
│   ├── views.py            # API + map page
│   ├── urls.py
│   ├── services/
│   │   ├── geocoding.py    # Nominatim + cache
│   │   ├── osrm.py         # Routing client
│   │   ├── fuel_optimizer.py
│   │   ├── planner.py      # Orchestrates the full plan
│   │   └── geo.py          # Distance / corridor helpers
│   ├── management/commands/
│   │   └── load_fuel_stations.py
│   └── templates/routing/map.html
├── data/
│   ├── fuel-prices-for-be-assessment.csv
│   └── us_cities.csv       # City lat/lon for station geocoding
├── requirements.txt
├── manage.py
├── README.md
└── PROJECT_GUIDE.md        # This file
```

---

## 4. Setup and run

### Prerequisites

- Python **3.10+** (3.12/3.14 also fine)
- Internet access (for OSRM / Nominatim / map tiles)
- macOS, Linux, or Windows

### Step-by-step setup

Open a terminal in the project folder (`work/`), then run:

```bash
# 1) Create and activate a virtual environment
python3 -m venv .venv

# macOS / Linux
source .venv/bin/activate

# Windows (PowerShell)
# .venv\Scripts\Activate.ps1

# 2) Install dependencies
pip install -r requirements.txt

# 3) Create database tables
python manage.py migrate

# 4) Import fuel stations from the CSV (one-time, or after CSV changes)
python manage.py load_fuel_stations

# 5) Start the server
python manage.py runserver
```

You should see something like:

```text
Starting development server at http://127.0.0.1:8000/
```

### Useful URLs after the server is running

| URL | Purpose |
|-----|---------|
| http://127.0.0.1:8000/ | Redirects to the map page |
| http://127.0.0.1:8000/map/ | Interactive map UI |
| http://127.0.0.1:8000/api/route/ | JSON API (also browsable in the browser) |
| http://127.0.0.1:8000/admin/ | Django admin (optional) |

### Stop the server

Press `Ctrl + C` in the terminal.

---

## 5. API reference

### Endpoint

```
GET  /api/route/
POST /api/route/
```

### Input parameters

| Name | Required | Description | Examples |
|------|----------|-------------|----------|
| `start` | Yes | Start location in the USA | `Chicago, IL` or `41.8781,-87.6298` |
| `finish` | Yes | End location in the USA | `Dallas, TX` or `32.7767,-96.7970` |

`end` is also accepted as an alias for `finish`.

### Important response fields

| Field | Meaning |
|-------|---------|
| `route.geometry` | GeoJSON LineString of the path (for maps) |
| `route.distance_miles` | Total route distance |
| `route.interactive_map_url` | Link to this app’s Leaflet map |
| `fuel_stops` | Recommended fuel stops (name, price, gallons, cost, lat/lon, mile marker) |
| `total_fuel_cost_usd` | Total money spent on purchased fuel |
| `total_gallons_purchased` | Gallons bought at stops |
| `external_api_calls` | How many upstream HTTP calls were made (target: 1–3) |

---

## 6. Testing with Postman

### 6.1 Create a request (GET — easiest)

1. Open **Postman**
2. Click **New → HTTP Request**
3. Set method to **GET**
4. Enter URL:

```text
http://127.0.0.1:8000/api/route/
```

5. Open the **Params** tab and add:

| Key | Value |
|-----|-------|
| `start` | `Chicago, IL` |
| `finish` | `Dallas, TX` |

6. Click **Send**

Postman will call:

```text
http://127.0.0.1:8000/api/route/?start=Chicago,%20IL&finish=Dallas,%20TX
```

### 6.2 POST with JSON body

1. Method: **POST**
2. URL: `http://127.0.0.1:8000/api/route/`
3. Open **Headers** and add:

| Key | Value |
|-----|-------|
| `Content-Type` | `application/json` |

4. Open **Body** → select **raw** → choose **JSON**
5. Paste:

```json
{
  "start": "Denver, CO",
  "finish": "Kansas City, MO"
}
```

6. Click **Send**

### 6.3 Faster test using coordinates (only 1 external API call)

Use lat/lon so Nominatim is skipped:

**GET params**

| Key | Value |
|-----|-------|
| `start` | `41.8781,-87.6298` |
| `finish` | `32.7767,-96.7970` |

or **POST body**

```json
{
  "start": "41.8781,-87.6298",
  "finish": "32.7767,-96.7970"
}
```

Expected: `external_api_calls` = `1` (OSRM only).

### 6.4 More sample Postman cases

#### Short trip (often $0 fuel purchase — fits in starting full tank)

```json
{
  "start": "40.7128,-74.0060",
  "finish": "39.9526,-75.1652"
}
```

(New York, NY → Philadelphia, PA)

#### Medium trip

```json
{
  "start": "Chicago, IL",
  "finish": "Dallas, TX"
}
```

#### Long trip (many fuel stops)

```json
{
  "start": "34.0522,-118.2437",
  "finish": "40.7128,-74.0060"
}
```

(Los Angeles, CA → New York, NY)

#### Missing input (should return HTTP 400)

Call `/api/route/` with no `start` / `finish`.

### 6.5 What a successful response looks like

You should get **HTTP 200** and JSON similar to:

```json
{
  "start": {
    "query": "Chicago, IL",
    "latitude": 41.87556,
    "longitude": -87.62442,
    "display_name": "Chicago, ..."
  },
  "finish": { "...": "..." },
  "route": {
    "distance_miles": 966.9,
    "duration_minutes": 850.2,
    "geometry": {
      "type": "LineString",
      "coordinates": [[-87.62, 41.87], ["..."]]
    },
    "interactive_map_url": "http://127.0.0.1:8000/map/?start=Chicago,%20IL&finish=Dallas,%20TX"
  },
  "fuel_stops": [
    {
      "name": "Some Truck Stop",
      "city": "Marion",
      "state": "IL",
      "retail_price": 2.929,
      "gallons_purchased": 29.357,
      "cost_usd": 85.99,
      "distance_along_route_miles": 317.27,
      "latitude": 37.73,
      "longitude": -88.93
    }
  ],
  "total_fuel_cost_usd": 134.79,
  "total_gallons_purchased": 46.69,
  "external_api_calls": 1
}
```

### 6.6 Save a Postman collection (optional)

1. In Postman: **New → Collection** → name it `Fuel Route Planner`
2. Add the GET and POST requests above into that collection
3. Optionally set a collection variable:

| Variable | Value |
|----------|-------|
| `baseUrl` | `http://127.0.0.1:8000` |

4. Use URL: `{{baseUrl}}/api/route/`

---

## 7. Testing the map in a browser

With the server running, open:

```text
http://127.0.0.1:8000/map/?start=Chicago,%20IL&finish=Dallas,%20TX
```

You should see:

- The route drawn on an OpenStreetMap basemap
- Start / finish markers
- Orange markers for recommended fuel stops
- Sidebar with total cost and stop details

---

## 8. Testing from the terminal (optional)

```bash
# GET with place names
curl "http://127.0.0.1:8000/api/route/?start=Chicago,%20IL&finish=Dallas,%20TX"

# POST with JSON
curl -X POST http://127.0.0.1:8000/api/route/ \
  -H "Content-Type: application/json" \
  -d '{"start":"Denver, CO","finish":"Kansas City, MO"}'

# Coordinates-only (fastest; 1 external call)
curl "http://127.0.0.1:8000/api/route/?start=41.8781,-87.6298&finish=32.7767,-96.7970"
```

Run unit tests:

```bash
python manage.py test routing
```

---

## 9. Troubleshooting

| Problem | What to try |
|---------|-------------|
| `Connection refused` in Postman | Make sure `python manage.py runserver` is running |
| `Could not geocode location` | Use a clearer USA place (`City, ST`) or pass `lat,lon` |
| `no fuel station within ... range` | Route may pass through areas with sparse CSV coverage; try a major interstate city pair |
| Slow first request with city names | Normal — Nominatim is rate-limited (~1s each) and then cached |
| Empty / wrong fuel DB | Re-run `python manage.py load_fuel_stations` |
| OSRM / map errors | Check internet connection; public OSRM can occasionally be busy — retry |

---

## 10. Quick checklist for reviewers

1. `pip install -r requirements.txt`
2. `python manage.py migrate`
3. `python manage.py load_fuel_stations`
4. `python manage.py runserver`
5. In Postman: GET `http://127.0.0.1:8000/api/route/?start=Chicago,%20IL&finish=Dallas,%20TX`
6. Confirm response includes `route.geometry`, `fuel_stops`, and `total_fuel_cost_usd`
7. Open `interactive_map_url` from the response in a browser
