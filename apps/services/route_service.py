import hashlib
import logging
from decimal import Decimal
from django.core.cache import cache
from django.conf import settings
from shapely.geometry import LineString
from apps.fuel.models import FuelStation
from apps.routing.client import ORSRoutingClient
from apps.optimizer.engine import FuelStationData
from apps.optimizer.proximity import filter_stations_by_corridor
from apps.optimizer.dp_solver import solve_optimal_fuel_stops

logger = logging.getLogger(__name__)

class RouteService:
    def __init__(self):
        self.routing_client = ORSRoutingClient()

    def get_optimal_route(self, origin: str, destination: str) -> dict:
        """
        Coordinates geocoding, routing, spatial candidate filtering, and cost optimization.
        Integrates Redis Caching with SHA-256 keys.
        """
        # 1. Normalize query and compute SHA-256 cache key
        norm_origin = origin.strip().lower()
        norm_dest = destination.strip().lower()
        cache_raw = f"{norm_origin}|{norm_dest}"
        cache_hash = hashlib.sha256(cache_raw.encode("utf-8")).hexdigest()
        cache_key = f"route:{cache_hash}"

        # 2. Check Cache
        cached_result = None
        try:
            cached_result = cache.get(cache_key)
        except Exception as e:
            logger.warning(f"Redis cache is unavailable for get: {e}")

        if cached_result:
            logger.info(f"Cache HIT for route: {origin} -> {destination}")
            cached_result["meta"]["cache_hit"] = True
            return cached_result

        logger.info(f"Cache MISS for route: {origin} -> {destination}")

        # 3. Geocode endpoints via ORS
        start_coords = self.routing_client.geocode(origin)
        end_coords = self.routing_client.geocode(destination)

        # 4. Fetch routing geometry from ORS
        route_geojson = self.routing_client.get_route_geojson(start_coords, end_coords)

        feature = route_geojson["features"][0]
        properties = feature["properties"]
        geometry = feature["geometry"]
        bbox = feature["bbox"]  # [min_lon, min_lat, max_lon, max_lat]

        # Convert meters to miles
        distance_meters = properties["summary"]["distance"]
        distance_miles = distance_meters / 1609.344

        duration_seconds = properties["summary"]["duration"]
        duration_minutes = duration_seconds / 60.0

        # Transform coordinate structure to list of (lat, lon) tuples
        route_points = [(float(pt[1]), float(pt[0])) for pt in geometry["coordinates"]]

        # 5. Database optimization: query within buffered bounding box of route
        buffer_deg = settings.CORRIDOR_BUFFER_MILES / 69.0
        min_lon, min_lat, max_lon, max_lat = bbox

        db_stations = FuelStation.objects.filter(
            latitude__range=(min_lat - buffer_deg, max_lat + buffer_deg),
            longitude__range=(min_lon - buffer_deg, max_lon + buffer_deg)
        )

        # Map ORM models to lightweight Python dataclasses
        stations_data = []
        for station in db_stations:
            stations_data.append(
                FuelStationData(
                    opis_id=station.opis_id,
                    name=station.name,
                    address=station.address,
                    city=station.city,
                    state=station.state,
                    latitude=station.latitude,
                    longitude=station.longitude,
                    price=station.price
                )
            )

        # 6. Spatial corridor filtering
        corridor_stations = filter_stations_by_corridor(
            route_points=route_points,
            stations=stations_data,
            buffer_miles=settings.CORRIDOR_BUFFER_MILES
        )

        # Convert coordinates to degrees space for DP projections
        route_coords = [(pt[1], pt[0]) for pt in route_points]
        line = LineString(route_coords)
        total_length_degrees = line.length

        # 7. Execute Dynamic Programming solver
        opt_result = solve_optimal_fuel_stops(
            total_distance_miles=distance_miles,
            vehicle_range_miles=settings.VEHICLE_RANGE_MILES,
            mpg=settings.VEHICLE_MPG,
            stations_with_projection=corridor_stations,
            total_length_degrees=total_length_degrees
        )

        # 8. Format JSON output
        response_data = {
            "origin": origin,
            "destination": destination,
            "total_distance_miles": opt_result.total_distance_miles,
            "total_gallons_needed": float(opt_result.total_gallons_needed),
            "total_fuel_cost_usd": float(opt_result.total_fuel_cost_usd),
            "vehicle": {
                "range_miles": settings.VEHICLE_RANGE_MILES,
                "mpg": settings.VEHICLE_MPG
            },
            "fuel_stops": [
                {
                    "stop_number": stop.stop_number,
                    "opis_id": stop.opis_id,
                    "name": stop.name,
                    "address": stop.address,
                    "city": stop.city,
                    "state": stop.state,
                    "latitude": stop.latitude,
                    "longitude": stop.longitude,
                    "price_per_gallon": float(stop.price_per_gallon),
                    "gallons_to_fill": float(stop.gallons_to_fill),
                    "cost_at_stop_usd": float(stop.cost_at_stop_usd),
                    "miles_from_previous_stop": stop.miles_from_previous_stop
                } for stop in opt_result.fuel_stops
            ],
            "route": {
                "geometry": geometry,
                "duration_minutes": round(duration_minutes, 1)
            },
            "meta": {
                "cache_hit": False
            }
        }

        # 9. Store in Redis
        try:
            cache.set(cache_key, response_data, timeout=settings.CACHE_TTL_SECONDS)
        except Exception as e:
            logger.warning(f"Failed to store result in Redis: {e}")

        return response_data
