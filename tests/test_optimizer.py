from decimal import Decimal
import pytest
from apps.optimizer.engine import FuelStationData
from apps.optimizer.proximity import filter_stations_by_corridor
from apps.optimizer.dp_solver import solve_optimal_fuel_stops, RouteUnreachableError

def test_optimizer_no_stops_needed():
    # Route is 400 miles (max range 500), no stops needed
    stations = []
    total_distance = 400.0
    vehicle_range = 500.0
    mpg = 10.0
    total_length_deg = 5.0
    
    result = solve_optimal_fuel_stops(
        total_distance, vehicle_range, mpg, stations, total_length_deg
    )
    
    assert result.total_distance_miles == 400.0
    assert result.total_gallons_needed == Decimal("40.00")
    assert result.total_fuel_cost_usd == Decimal("0.0")  # Started full
    assert len(result.fuel_stops) == 0

def test_optimizer_one_stop():
    # Route is 700 miles, needs one stop
    # Station at mile marker 350 (ratio 0.5 of 10.0 deg)
    station = FuelStationData(
        opis_id=1,
        name="Pilot",
        address="123 Road",
        city="Test",
        state="TS",
        latitude=35.0,
        longitude=-90.0,
        price=Decimal("3.00")
    )
    
    stations_with_projection = [(station, 5.0)]  # projected at 5.0 / 10.0 = 50% along the route
    
    result = solve_optimal_fuel_stops(
        total_distance_miles=700.0,
        vehicle_range_miles=500.0,
        mpg=10.0,
        stations_with_projection=stations_with_projection,
        total_length_degrees=10.0
    )
    
    assert result.total_distance_miles == 700.0
    assert len(result.fuel_stops) == 1
    stop = result.fuel_stops[0]
    assert stop.opis_id == 1
    # We must buy enough fuel at mile 350 to cover 350 remaining miles -> 35 gallons * $3.00 = $105.00
    assert stop.gallons_to_fill == Decimal("35.0")
    assert stop.cost_at_stop_usd == Decimal("105.00")

def test_optimizer_prefers_cheaper():
    # Route is 700 miles. We have two stations within range:
    # Station 1: Mile 300, price $3.00
    # Station 2: Mile 350, price $2.00
    # Both are within 500 miles from origin and within 500 miles from destination.
    # The solver should choose Station 2 because it's cheaper.
    s1 = FuelStationData(1, "Pilot", "Road", "Test", "TS", 35.0, -90.0, Decimal("3.00"))
    s2 = FuelStationData(2, "Loves", "Road", "Test", "TS", 35.0, -90.0, Decimal("2.00"))
    
    # 10.0 deg total length.
    # Mile 300 -> ratio 3/7 -> proj 4.28
    # Mile 350 -> ratio 3.5/7 -> proj 5.0
    stations = [
        (s1, 4.2857),
        (s2, 5.0)
    ]
    
    result = solve_optimal_fuel_stops(
        total_distance_miles=700.0,
        vehicle_range_miles=500.0,
        mpg=10.0,
        stations_with_projection=stations,
        total_length_degrees=10.0
    )
    
    assert len(result.fuel_stops) == 1
    assert result.fuel_stops[0].opis_id == 2  # Loves (cheaper)
    assert result.total_fuel_cost_usd == Decimal("70.00") # (700-350)/10 * $2.00 = 70.00

def test_optimizer_unreachable():
    # Route is 1200 miles. Max range 500. No stations. Unreachable.
    with pytest.raises(RouteUnreachableError):
        solve_optimal_fuel_stops(
            total_distance_miles=1200.0,
            vehicle_range_miles=500.0,
            mpg=10.0,
            stations_with_projection=[],
            total_length_degrees=10.0
        )

def test_optimizer_corridor_filter():
    # Route goes from (0,0) to (10,0) (horizontal line)
    # Station A at (5, 0.05) -> within 10 miles buffer (~0.14 deg)
    # Station B at (5, 1.0) -> outside buffer
    s1 = FuelStationData(1, "Inside", "Road", "Test", "TS", 0.05, 5.0, Decimal("3.00"))
    s2 = FuelStationData(2, "Outside", "Road", "Test", "TS", 1.0, 5.0, Decimal("3.00"))
    
    route_points = [(0.0, 0.0), (0.0, 10.0)]
    filtered = filter_stations_by_corridor(route_points, [s1, s2], buffer_miles=10.0)
    
    assert len(filtered) == 1
    assert filtered[0][0].opis_id == 1
