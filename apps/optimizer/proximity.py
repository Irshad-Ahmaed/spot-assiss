from shapely.geometry import LineString, Point
from .engine import FuelStationData
from typing import List, Tuple

def filter_stations_by_corridor(
    route_points: List[Tuple[float, float]],  # List of (lat, lon)
    stations: List[FuelStationData],
    buffer_miles: float = 10.0
) -> List[Tuple[FuelStationData, float]]:
    """
    Filters stations within buffer_miles of the route and projects them.
    Returns: List of (FuelStationData, projection_distance) sorted by projection_distance.
    """
    if not route_points or not stations:
        return []
        
    # Convert route to Shapely LineString of (longitude, latitude)
    route_coords = [(lon, lat) for lat, lon in route_points]
    line = LineString(route_coords)
    
    # 1 degree ≈ 69.0 miles
    buffer_degrees = buffer_miles / 69.0
    corridor = line.buffer(buffer_degrees)
    
    candidates = []
    for station in stations:
        point = Point(station.longitude, station.latitude)
        if corridor.contains(point):
            # Project station onto the line to get distance along the route
            projection_distance = line.project(point)
            candidates.append((station, projection_distance))
            
    # Sort candidates by their position along the route
    candidates.sort(key=lambda x: x[1])
    return candidates
