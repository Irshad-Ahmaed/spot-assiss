from decimal import Decimal
from typing import List, Tuple
from .engine import FuelStationData, FuelStopResult, RouteOptimizationResult

class RouteUnreachableError(Exception):
    pass

def solve_optimal_fuel_stops(
    total_distance_miles: float,
    vehicle_range_miles: float,
    mpg: float,
    stations_with_projection: List[Tuple[FuelStationData, float]],
    total_length_degrees: float
) -> RouteOptimizationResult:
    """
    Finds the cheapest sequence of fuel stops using Dynamic Programming.
    Assumptions:
    - Vehicle starts with a full tank (500 miles range).
    - Refuels completely at each selected stop.
    - Money arithmetic uses Decimal.
    """
    # Build nodes: Node 0 (Origin), Node 1..N (Stations), Node N+1 (Destination)
    # Each node has: mile_marker, price, station_data (None for origin/destination)
    nodes = []
    
    # Origin node
    nodes.append({
        "mile": 0.0,
        "price": Decimal("0.0"),
        "station": None
    })
    
    # Station nodes
    for station, proj_dist in stations_with_projection:
        # Map projected distance in degrees to mile marker along the route
        if total_length_degrees > 0:
            ratio = proj_dist / total_length_degrees
            mile_marker = ratio * total_distance_miles
        else:
            mile_marker = 0.0
            
        nodes.append({
            "mile": mile_marker,
            "price": station.price,
            "station": station
        })
        
    # Destination node
    nodes.append({
        "mile": total_distance_miles,
        "price": Decimal("0.0"),
        "station": None
    })
    
    num_nodes = len(nodes)
    
    # DP table: dp[i] is the minimum cost to reach node i
    dp = [Decimal("Infinity")] * num_nodes
    parent = [-1] * num_nodes
    
    dp[0] = Decimal("0.0")
    
    # Solve DP
    for j in range(1, num_nodes):
        for i in range(j):
            dist = nodes[j]["mile"] - nodes[i]["mile"]
            if dist <= vehicle_range_miles:
                # Cost of traveling from i to j
                # If starting node is origin (i == 0), the fuel is free (started full)
                if i == 0:
                    cost_leg = Decimal("0.0")
                else:
                    gallons_needed = Decimal(str(dist)) / Decimal(str(mpg))
                    cost_leg = gallons_needed * nodes[i]["price"]
                    
                if dp[i] + cost_leg < dp[j]:
                    dp[j] = dp[i] + cost_leg
                    parent[j] = i
                    
    # Check if reachable
    if dp[-1] == Decimal("Infinity"):
        raise RouteUnreachableError(
            f"No route found within the {vehicle_range_miles}-mile vehicle range constraint."
        )
        
    # Reconstruct path
    stops_indices = []
    curr = parent[-1]
    while curr > 0:  # Do not include the origin (index 0) in the stops list
        stops_indices.append(curr)
        curr = parent[curr]
        
    stops_indices.reverse()
    
    # Generate fuel stop result objects
    fuel_stops = []
    prev_mile = 0.0
    
    for idx, node_idx in enumerate(stops_indices):
        node = nodes[node_idx]
        station = node["station"]
        
        # Calculate miles from previous stop (or origin)
        miles_from_prev = node["mile"] - prev_mile
        
        # Find next node in path (either next stop or destination)
        next_node_idx = stops_indices[idx + 1] if idx + 1 < len(stops_indices) else num_nodes - 1
        dist_to_next = nodes[next_node_idx]["mile"] - node["mile"]
        
        # Gallons needed to reach the next stop (and cost at current stop to buy that fuel)
        gallons_to_fill = Decimal(str(dist_to_next)) / Decimal(str(mpg))
        cost_at_stop = (gallons_to_fill * station.price).quantize(Decimal("0.01"))
        
        fuel_stops.append(
            FuelStopResult(
                stop_number=idx + 1,
                opis_id=station.opis_id,
                name=station.name,
                address=station.address,
                city=station.city,
                state=station.state,
                latitude=station.latitude,
                longitude=station.longitude,
                price_per_gallon=station.price,
                gallons_to_fill=gallons_to_fill.quantize(Decimal("0.01")),
                cost_at_stop_usd=cost_at_stop,
                miles_from_previous_stop=round(miles_from_prev, 1)
            )
        )
        prev_mile = node["mile"]
        
    total_gallons_needed = Decimal(str(total_distance_miles)) / Decimal(str(mpg))
    total_fuel_cost = dp[-1].quantize(Decimal("0.01"))
    
    return RouteOptimizationResult(
        total_distance_miles=round(total_distance_miles, 1),
        total_gallons_needed=total_gallons_needed.quantize(Decimal("0.01")),
        total_fuel_cost_usd=total_fuel_cost,
        fuel_stops=fuel_stops
    )
