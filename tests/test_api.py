from unittest.mock import patch
import pytest
from django.urls import reverse
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient
from apps.fuel.models import FuelStation

@pytest.mark.django_db
@override_settings(CACHES={
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    }
})
def test_health_view():
    client = APIClient()
    url = reverse("health")
    response = client.get(url)
    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "healthy"
    assert response.data["checks"]["database"] == "ok"

@pytest.mark.django_db
def test_api_missing_origin():
    client = APIClient()
    url = reverse("route")
    
    # Missing origin
    response = client.get(url, {"destination": "Dallas, TX"})
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "error" in response.data
    
    # Missing destination
    response = client.get(url, {"origin": "Chicago, IL"})
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "error" in response.data

@pytest.mark.django_db
@override_settings(CACHES={
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    }
})
@patch("apps.services.route_service.ORSRoutingClient")
def test_api_valid_route(mock_client_class):
    # Set up mock instance
    mock_client = mock_client_class.return_value
    mock_client.geocode.side_effect = [
        (41.8781, -87.6298),  # Chicago
        (32.7767, -96.7970)   # Dallas
    ]
    
    # Mock GeoJSON with summary and simple coordinates line
    mock_client.get_route_geojson.return_value = {
        "features": [
            {
                "bbox": [-96.7970, 32.7767, -87.6298, 41.8781],
                "properties": {
                    "summary": {
                        "distance": 1482931.2,  # meters (~921.4 miles)
                        "duration": 52912.0
                    }
                },
                "geometry": {
                    "coordinates": [
                        [-87.6298, 41.8781],
                        [-90.0, 37.0],
                        [-93.4, 34.9],
                        [-96.7970, 32.7767]
                    ],
                    "type": "LineString"
                }
            }
        ]
    }
    
    # Create two dummy fuel stations in DB that sit near the route
    FuelStation.objects.create(
        opis_id=999,
        name="Test Stop 1",
        address="I-55",
        city="Midway",
        state="IL",
        latitude=37.0,
        longitude=-90.0,
        price=3.50
    )
    FuelStation.objects.create(
        opis_id=888,
        name="Test Stop 2",
        address="I-40",
        city="Ozark",
        state="AR",
        latitude=34.9,
        longitude=-93.4,
        price=3.10
    )
    
    client = APIClient()
    url = reverse("route")
    response = client.get(url, {"origin": "Chicago, IL", "destination": "Dallas, TX"})
    
    assert response.status_code == status.HTTP_200_OK
    assert response.data["origin"] == "Chicago, IL"
    assert response.data["destination"] == "Dallas, TX"
    assert response.data["total_distance_miles"] > 0
    assert len(response.data["fuel_stops"]) == 2
    assert response.data["fuel_stops"][0]["opis_id"] == 999
    assert response.data["fuel_stops"][1]["opis_id"] == 888
    assert response.data["meta"]["cache_hit"] is False
