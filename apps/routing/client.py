import logging
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
from django.conf import settings

logger = logging.getLogger(__name__)

class ORSRoutingClientError(Exception):
    pass

class ORSRoutingClient:
    def __init__(self):
        self.api_key = settings.ORS_API_KEY
        self.timeout = settings.ORS_TIMEOUT_SECONDS
        self.max_retries = settings.ORS_MAX_RETRIES
        
        # Setup session with retry policy
        self.session = requests.Session()
        retry_strategy = Retry(
            total=self.max_retries,
            backoff_factor=1,  # 1s, 2s, 4s...
            status_forcelist=[429, 500, 502, 503, 504],
            raise_on_status=False
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

    def geocode(self, text: str) -> tuple[float, float]:
        """
        Geocodes a text address (e.g. 'Chicago, IL') to (latitude, longitude).
        Returns: (latitude, longitude)
        """
        if not self.api_key:
            raise ORSRoutingClientError("ORS API Key not configured in settings.")

        url = "https://api.openrouteservice.org/geocode/search"
        params = {
            "api_key": self.api_key,
            "text": text,
            "boundary.country": "US",
            "size": 1
        }
        
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
            
            features = data.get("features", [])
            if not features:
                raise ORSRoutingClientError(f"Could not geocode location: '{text}'")
            
            # GeoJSON coordinates are [longitude, latitude]
            coords = features[0]["geometry"]["coordinates"]
            return float(coords[1]), float(coords[0])
            
        except requests.RequestException as e:
            logger.error(f"Geocoding request failed: {e}")
            raise ORSRoutingClientError(f"Geocoding service error: {e}")

    def get_route_geojson(self, start_coords: tuple[float, float], end_coords: tuple[float, float]) -> dict:
        """
        Fetches the driving route between two points in GeoJSON format.
        start_coords: (lat, lon)
        end_coords: (lat, lon)
        Returns: GeoJSON dict
        """
        if not self.api_key:
            raise ORSRoutingClientError("ORS API Key not configured in settings.")

        url = "https://api.openrouteservice.org/v2/directions/driving-car/geojson"
        headers = {
            "Authorization": self.api_key,
            "Content-Type": "application/json"
        }
        
        # GeoJSON is [longitude, latitude]
        body = {
            "coordinates": [
                [start_coords[1], start_coords[0]],
                [end_coords[1], end_coords[0]]
            ],
            "instructions": False
        }
        
        try:
            response = self.session.post(url, headers=headers, json=body, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            logger.error(f"Routing request failed: {e}")
            raise ORSRoutingClientError(f"Routing service error: {e}")
