"""
Route Intelligence Platform — FastAPI Backend v2.0
===================================================
Data sources:
  Routes    → routes_data.csv  (CSV file, replaces Redash Query 3080)
  Customers → Redash Query 3097 (live with min_orders + start_date params)

Endpoints:
  GET  /health
  GET  /api/routes                → all routes from CSV
  POST /api/reload-csv            → hot-reload CSV without restart
  GET  /api/customers             → customers from Redash 3097
  POST /api/analyze-route         → full analysis pipeline
  POST /api/optimize-route        → VRP optimization (OR-Tools)
"""
import math
import os
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from services.csv_service         import load_routes, get_route_by_id, reload_csv
from services.redash_service      import RedashService
from services.graphhopper_service import GraphHopperService
from services.vrp_solver          import VRPSolver
from services.profitability       import ProfitabilityService
from models.schemas               import RouteAnalysisRequest, OptimizeRouteRequest


# ── App ────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Route Intelligence Platform",
    description="Routes from CSV · Customers from Redash · GraphHopper · OR-Tools",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Service singletons ─────────────────────────────────────────────────
redash      = RedashService()
graphhopper = GraphHopperService()
vrp_solver  = VRPSolver()
profit_svc  = ProfitabilityService()


# ══════════════════════════════════════════════════════════════════════ #
#  Health                                                                #
# ══════════════════════════════════════════════════════════════════════ #

@app.get("/")
def root():
    return {"status": "ok"}

@app.get("/health", tags=["System"])
async def health():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}


# ══════════════════════════════════════════════════════════════════════ #
#  Routes — CSV                                                          #
# ══════════════════════════════════════════════════════════════════════ #

@app.get("/api/routes", tags=["Routes"])
async def get_routes():
    """Return all routes loaded from routes_data.csv."""
    try:
        routes = load_routes()
        return {
            "routes": [
                {
                    "route_id":        r["route_id"],
                    "route_name":      r["route_name"],
                    "city_cd":         r["city_cd"],
                    "delivery_count":  r["delivery_count"],
                    "monthly_revenue": r["monthly_revenue"],
                    "waypoint_count":  len(r["waypoints"]),
                }
                for r in routes
            ],
            "count": len(routes),
        }
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"CSV load error: {e}")


@app.post("/api/reload-csv", tags=["Routes"])
async def reload_routes_csv():
    """Hot-reload routes_data.csv from disk without restarting the server."""
    try:
        routes = reload_csv()
        return {"status": "ok", "routes_loaded": len(routes)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════════════════ #
#  Customers — Redash 3097                                               #
# ══════════════════════════════════════════════════════════════════════ #

@app.get("/api/customers", tags=["Customers"])
async def get_customers(
    min_orders: int           = Query(1, ge=1),
    after_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
):
    try:
        customers = await redash.fetch_customers(
            min_orders=min_orders,
            start_date=after_date,
        )
        valid = [_public(c) for c in customers if c["_has_coords"]]
        return {"customers": valid, "count": len(valid)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Redash error: {e}")


# ══════════════════════════════════════════════════════════════════════ #
#  Analyse Route                                                         #
# ══════════════════════════════════════════════════════════════════════ #

@app.post("/api/analyze-route", tags=["Analysis"])
async def analyze_route(req: RouteAnalysisRequest):
    """
    Full analysis pipeline:
    1. Load route waypoints from CSV
    2. Fetch ALL eligible customers from Redash once (cached)
    3. Compute road distances via GraphHopper (Haversine fallback)
    4. Classify each customer as on_route or off_route by road radius
    5. Calculate route profitability using the cost model
    """
    # ── 1. Route from CSV ──────────────────────────────────────────────
    route = get_route_by_id(req.route_id)
    if not route:
        raise HTTPException(
            status_code=404,
            detail=f"Route '{req.route_id}' not found in routes_data.csv",
        )
    route_points = route["waypoints"]
    if not route_points:
        raise HTTPException(
            status_code=422,
            detail=f"Route '{req.route_id}' has no waypoints in the CSV",
        )

    # ── 2. Single Redash fetch (hits cache on repeat calls) ───────────
    # FIX: was called twice (once for eligible, once for route_customers)
    # Now fetched once and split in Python — second call is free either way
    # thanks to RedashService cache, but one network round-trip is cleaner.
    try:
        all_customers = await redash.fetch_customers(
            min_orders=req.min_orders,
            start_date=req.after_date,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Redash error: {e}")

    route_id_str = str(req.route_id)

    # Split in one pass — avoids iterating the list 3 times
    route_customers: list = []
    eligible:        list = []
    for c in all_customers:
        if not c["_has_coords"]:
            continue
        if c["current_route_id"] == route_id_str:
            route_customers.append(c)
        else:
            eligible.append(c)

    # ── 3 & 4. Classify eligible customers by road distance ────────────
    on_route:  list = []
    off_route: list = []

    for cust in eligible:
        clat, clng = cust["latitude"], cust["longitude"]

        # Nearest waypoint by aerial distance (cheap pre-filter)
        nearest = min(
            route_points,
            key=lambda p: _haversine_km(clat, clng, p["lat"], p["lng"]),
        )
        aerial_km = _haversine_km(clat, clng, nearest["lat"], nearest["lng"])

        # 3× buffer: skip GraphHopper call for clearly out-of-range customers
        if aerial_km > req.radius_km * 3:
            off_route.append({
                **_public(cust),
                "road_distance_km": round(aerial_km, 2),
                "classification":   "off_route",
            })
            continue

        # Road distance via GraphHopper (with Haversine fallback built-in)
        road_km = await graphhopper.road_distance(
            clat, clng, nearest["lat"], nearest["lng"]
        )
        cls = "on_route" if road_km <= req.radius_km else "off_route"
        entry = {
            **_public(cust),
            "road_distance_km": round(road_km, 2),
            "classification":   cls,
        }
        (on_route if cls == "on_route" else off_route).append(entry)

    # ── 5. Profitability ───────────────────────────────────────────────
    total_revenue     = sum(c["total_revenue"] for c in route_customers)
    total_orders      = sum(c["total_orders"]  for c in route_customers)
    total_distance_km = await graphhopper.route_total_distance(route_points)
    incentive         = route.get("incentive", 0.0)

    profitability = profit_svc.calculate(
        total_distance_km=total_distance_km,
        total_orders=total_orders,
        total_revenue=total_revenue,
        incentive=incentive,
    )

    return {
        "route_id":             req.route_id,
        "route_name":           route["route_name"],
        "waypoints":            route_points,
        "on_route_customers":   on_route,
        "off_route_customers":  off_route,
        "profitability":        profitability,
        "total_distance_km":    round(total_distance_km, 2),
        "route_customer_count": len(route_customers),
    }


# ══════════════════════════════════════════════════════════════════════ #
#  Optimise Route — VRP                                                  #
# ══════════════════════════════════════════════════════════════════════ #

@app.post("/api/optimize-route", tags=["Optimization"])
async def optimize_route(req: OptimizeRouteRequest):
    """
    VRP optimization:
    1. Pool = existing route customers + top-50 eligible nearby (by revenue)
    2. Build NxN distance matrix via GraphHopper (Haversine fallback)
    3. Solve with OR-Tools (greedy fallback if not installed)
    4. Return N optimized route options each with full profitability data
    """
    route = get_route_by_id(req.route_id)
    if not route:
        raise HTTPException(
            status_code=404,
            detail=f"Route '{req.route_id}' not found in routes_data.csv",
        )

    # FIX: pass after_date from request if present (was hardcoded to None)
    try:
        all_customers = await redash.fetch_customers(
            min_orders=req.min_orders,
            start_date=getattr(req, "after_date", None),
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Redash error: {e}")

    route_id_str = str(req.route_id)

    base = [
        c for c in all_customers
        if c["_has_coords"] and c["current_route_id"] == route_id_str
    ]
    nearby = sorted(
        [c for c in all_customers
         if c["_has_coords"] and c["current_route_id"] != route_id_str],
        key=lambda x: x["total_revenue"],
        reverse=True,
    )[:50]

    pool = base + nearby
    if not pool:
        raise HTTPException(
            status_code=422,
            detail="No customers available for optimization",
        )

    depot_pt = (
        route["waypoints"][0]
        if route["waypoints"]
        else {"lat": pool[0]["latitude"], "lng": pool[0]["longitude"]}
    )
    locations = [depot_pt] + [
        {"lat": c["latitude"], "lng": c["longitude"]} for c in pool
    ]

    dist_matrix = await graphhopper.distance_matrix(locations)
    demands     = [0] + [c["total_orders"]  for c in pool]
    revenues    = [0.0] + [c["total_revenue"] for c in pool]

    raw_routes = vrp_solver.solve(
        distance_matrix=dist_matrix,
        demands=demands,
        revenues=revenues,
        num_vehicles=req.num_routes,
        depot=0,
    )

    incentive = route.get("incentive", 0.0)
    optimized = []

    for i, indices in enumerate(raw_routes):
        if len(indices) <= 2:   # depot → depot only, skip
            continue

        dist_m = sum(
            dist_matrix[indices[j]][indices[j + 1]]
            for j in range(len(indices) - 1)
            if indices[j] < len(dist_matrix)
            and indices[j + 1] < len(dist_matrix[0])
        )
        dist_km = dist_m / 1000
        custs   = [pool[idx - 1] for idx in indices if 0 < idx <= len(pool)]
        rev     = sum(c["total_revenue"] for c in custs)
        orders  = sum(c["total_orders"]  for c in custs)
        wpts    = [locations[idx] for idx in indices if idx < len(locations)]

        optimized.append({
            "route_index":       i,
            "label":             f"Route Option {i + 1}",
            "waypoints":         wpts,
            "customers":         [_public(c) for c in custs],
            "customer_count":    len(custs),
            "total_distance_km": round(dist_km, 2),
            "profitability":     profit_svc.calculate(
                total_distance_km=dist_km,
                total_orders=orders,
                total_revenue=rev,
                incentive=incentive,
            ),
        })

    return {
        "route_id":         req.route_id,
        "route_name":       route["route_name"],
        "optimized_routes": optimized,
    }


# ══════════════════════════════════════════════════════════════════════ #
#  Utility                                                               #
# ══════════════════════════════════════════════════════════════════════ #

def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) *
         math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    return R * 2 * math.asin(math.sqrt(max(0.0, a)))


def _public(c: dict) -> dict:
    """Strip internal-only keys (prefixed with _) before sending to frontend."""
    return {k: v for k, v in c.items() if not k.startswith("_")}