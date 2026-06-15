# FuelRoute API

A robust, cloud-native backend service designed to calculate the most cost-effective fueling stops for vehicles traveling across the United States. 

Given a starting location and destination, FuelRoute fetches the route geometry via OpenRouteService, filters candidate fuel stations along a 10-mile corridor of the route, and runs a custom Dynamic Programming algorithm to determine the optimal refuel locations.

## Project Overview

- **Core Problem Solved:** Identifying the absolute cheapest fuel stops for a long-distance route while adhering to vehicle range constraints (500 miles max range).
- **Tech Stack:** Django 5.x, Django REST Framework, Redis, Neon Serverless PostgreSQL, Pytest.
- **Algorithms:** Shapely geometry for spatial corridor buffering, and an in-memory Dynamic Programming (DP) state machine for optimal stop selection.

## Key Engineering Decisions

1. **Clean Architecture & Decoupling:** The Fuel Optimization Engine (`apps/optimizer/`) operates entirely on pure Python dataclasses and uses `decimal.Decimal` for strict financial accuracy. It is 100% decoupled from the Django ORM, HTTP layers, and Redis.
2. **Offline Coordinate Resolution:** To avoid rate limits, OPIS fuel stations without latitude/longitude were mapped offline by joining against a US Cities centroid dataset (`City + State`).
3. **Data Ingestion as a Command:** Loading the raw CSV data into the database is executed explicitly via `python manage.py load_fuel_stations`. This actively avoids `AppConfig.ready()` race conditions common in multi-worker Gunicorn deployments.
4. **Resilient Routing Integration:** The OpenRouteService (ORS) client implements strict timeouts (5s) and an exponential backoff retry policy (max 2 retries) to ensure high availability.
5. **Caching for Instant Response:** Identical route queries are hashed (SHA-256) and cached in Redis with a 24-hour TTL, enabling `<100ms` response times for repeat calculations.

## How to Setup & Run

### Prerequisites
- Python 3.10+
- Docker and Docker Compose (optional)
- OpenRouteService API Key

### Option A: Run Locally

1. Set up a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate  # (On Windows)
   pip install -r requirements/dev.txt
   ```
2. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   *Note: Ensure you have a local Redis server running, or update `REDIS_URL`.*
3. Run migrations and load data:
   ```bash
   python manage.py migrate
   python manage.py load_fuel_stations
   ```
4. Start the server:
   ```bash
   python manage.py runserver
   ```

### Option B: Run via Docker Compose (optional)

1. Clone the repository.
2. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
   *Edit the `.env` file to add your `ORS_API_KEY`.*
3. Build and spin up the web and Redis containers:
   ```bash
   docker-compose up --build
   ```
4. In a separate terminal window, ingest the fuel station data:
   ```bash
   docker-compose exec web python manage.py migrate
   docker-compose exec web python manage.py load_fuel_stations
   ```

## Testing

The project includes an extensive Pytest suite covering API endpoints, caching logic, edge cases, and algorithmic correctness.

```bash
pytest
```

## 📡 API Endpoints

### 1. Optimal Route Query
Calculates route directions and the optimal fuel stops.

**GET** `/api/v1/route/?origin=Chicago,IL&destination=Dallas,TX`

**Sample Response:**
```json
{
  "origin": "Chicago, IL",
  "destination": "Dallas, TX",
  "total_distance_miles": 921.4,
  "total_gallons_needed": 92.14,
  "total_fuel_cost_usd": 294.83,
  "vehicle": {
    "range_miles": 500,
    "mpg": 10
  },
  "fuel_stops": [
    {
      "stop_number": 1,
      "opis_id": 12345,
      "name": "PILOT TRAVEL CENTER #421",
      "address": "I-55, EXIT 80",
      "city": "Pontiac",
      "state": "IL",
      "latitude": 40.8811,
      "longitude": -88.6315,
      "price_per_gallon": 3.215,
      "gallons_to_fill": 50.0,
      "cost_at_stop_usd": 160.75,
      "miles_from_previous_stop": 98.3
    }
  ],
  "meta": {
    "cache_hit": false,
    "response_time_ms": 1842
  }
}
```

### 2. Diagnostics Health
Used by Docker healthchecks to ensure the database, Redis cache, and configurations are active.

**GET** `/api/v1/health/`
