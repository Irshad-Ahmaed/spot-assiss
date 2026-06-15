from dataclasses import dataclass
from decimal import Decimal
from typing import List

@dataclass
class FuelStationData:
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    latitude: float
    longitude: float
    price: Decimal

@dataclass
class FuelStopResult:
    stop_number: int
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    latitude: float
    longitude: float
    price_per_gallon: Decimal
    gallons_to_fill: Decimal
    cost_at_stop_usd: Decimal
    miles_from_previous_stop: float

@dataclass
class RouteOptimizationResult:
    total_distance_miles: float
    total_gallons_needed: Decimal
    total_fuel_cost_usd: Decimal
    fuel_stops: List[FuelStopResult]
