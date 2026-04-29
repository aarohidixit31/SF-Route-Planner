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
import asyncio
import math
import os
import re
import statistics
from datetime import datetime, date, timedelta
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


# ── Startup: warm customer cache so first user never waits ────────────
@app.on_event("startup")
async def on_startup():
    asyncio.create_task(_cache_warmer())


async def _cache_warmer():
    """Pre-warm the most common query combinations on boot, then refresh every 30 min."""
    ninety_days_ago = (date.today() - timedelta(days=90)).isoformat()
    combos = [
        (1, ""),
        (1, ninety_days_ago),
    ]
    while True:
        for min_orders, start_date in combos:
            try:
                rows = await redash.fetch_customers(
                    min_orders=min_orders, start_date=start_date
                )
                print(f"[Cache] ✅ Warmed key=({min_orders}, '{start_date}') → {len(rows)} rows")
            except Exception as e:
                print(f"[Cache] ❌ Warm failed for ({min_orders}, '{start_date}'): {e}")
        await asyncio.sleep(1800)


# ── Shutdown: close persistent HTTP client ────────────────────────────
@app.on_event("shutdown")
async def on_shutdown():
    await graphhopper.close()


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
    1. Load + deduplicate route waypoints from CSV
    2. Fetch ALL customers from Redash (cached)
    3. Split into route_customers (assigned) vs other_customers
    4. Classify assigned customers as on_route / off_route by radius
    4b. Find nearby_eligible: other-route customers physically within radius
    5. Profitability from assigned route_customers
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

    # Deduplicate + outlier filter (removes rogue GPS like BLR point in HYD route)
    raw_lats = [p["lat"] for p in route_points]
    raw_lngs = [p["lng"] for p in route_points]
    med_lat  = statistics.median(raw_lats)
    med_lng  = statistics.median(raw_lngs)

    seen = set()
    unique_points = []
    outliers = 0
    for p in route_points:
        if abs(p["lat"] - med_lat) > 0.5 or abs(p["lng"] - med_lng) > 0.5:
            outliers += 1
            continue
        key = (round(p["lat"], 4), round(p["lng"], 4))
        if key not in seen:
            seen.add(key)
            unique_points.append(p)

    route_points = unique_points
    print(f"[Analyze] Route {req.route_id}: {len(route['waypoints'])} raw → "
          f"{len(route_points)} unique waypoints ({outliers} outliers removed)")

    if not route_points:
        raise HTTPException(
            status_code=422,
            detail=f"Route '{req.route_id}' has no valid waypoints after outlier filtering",
        )

    # ── 2. Single Redash fetch ─────────────────────────────────────────
    after_date = req.after_date
    if after_date and not re.match(r'^\d{4}-\d{2}-\d{2}$', str(after_date)):
        print(f"[Analyze] ⚠️  Invalid after_date '{after_date}' — ignoring")
        after_date = None

    try:
        all_customers = await redash.fetch_customers(
            min_orders=req.min_orders,
            start_date=after_date,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Redash error: {e}")

    route_id_str = str(req.route_id).strip()
    print(f"[DEBUG] req.route_id='{route_id_str}'")
    print(f"[DEBUG] Sample Redash current_route_ids: {list({str(c.get('current_route_id', '')) for c in all_customers[:500]})[:15]}")

    # Split: assigned to THIS route vs everyone else
    route_customers = []
    other_customers = []
    for c in all_customers:
        if not c["_has_coords"]:
            continue
        cid = str(c.get("current_route_id") or "").strip()
        if cid == route_id_str:
            route_customers.append(c)
        else:
            other_customers.append(c)

    print(f"[Analyze] route_id='{route_id_str}' → "
          f"{len(route_customers)} assigned, {len(other_customers)} others, "
          f"{len(all_customers)} total")

    if not route_customers and all_customers:
        sample_ids = list({str(c.get("current_route_id")) for c in all_customers[:200]})[:10]
        print(f"[Analyze] ⚠️  Sample current_route_ids in Redash: {sample_ids}")

    # ── 3 & 4. Classify assigned customers as on_route / off_route ─────
    on_route  = []
    off_route = []

    for cust in route_customers:
        clat, clng = cust["latitude"], cust["longitude"]
        nearest = min(
            route_points,
            key=lambda p: _haversine_km(clat, clng, p["lat"], p["lng"]),
        )
        aerial_km = _haversine_km(clat, clng, nearest["lat"], nearest["lng"])

        # Use GH only if aerially close enough to matter
        if aerial_km <= req.radius_km * 1.5:
            road_km = await graphhopper.road_distance(
                clat, clng, nearest["lat"], nearest["lng"]
            )
        else:
            road_km = aerial_km * 1.3

        cls = "on_route" if road_km <= req.radius_km else "off_route"
        entry = {
            **_public(cust),
            "road_distance_km": round(road_km, 2),
            "classification":   cls,
        }
        (on_route if cls == "on_route" else off_route).append(entry)

    print(f"[Analyze] Assigned customers: {len(on_route)} on-route, "
          f"{len(off_route)} off-route")

    # ── 4b. Nearby eligible: other-route customers within radius ───────
    # BBox pre-filter first to avoid looping 53k customers
    bbox_others    = graphhopper.bbox_filter(other_customers, route_points, req.radius_km)
    nearby_eligible = []
    GH_THRESHOLD   = req.radius_km * 1.5

    print(f"[Analyze] BBox: {len(other_customers)} others → {len(bbox_others)} after filter")

    for cust in bbox_others:
        clat, clng = cust["latitude"], cust["longitude"]
        nearest = min(
            route_points,
            key=lambda p: _haversine_km(clat, clng, p["lat"], p["lng"]),
        )
        aerial_km = _haversine_km(clat, clng, nearest["lat"], nearest["lng"])

        # Hard cutoff — definitely outside radius
        if aerial_km > req.radius_km * 2.5:
            continue

        if aerial_km <= GH_THRESHOLD:
            road_km = await graphhopper.road_distance(
                clat, clng, nearest["lat"], nearest["lng"]
            )
        else:
            road_km = aerial_km * 1.3

        if road_km <= req.radius_km:
            nearby_eligible.append({
                **_public(cust),
                "road_distance_km": round(road_km, 2),
                "classification":   "nearby_eligible",
            })

    # Sort by proximity, cap at 100
    nearby_eligible.sort(key=lambda x: x["road_distance_km"])
    nearby_eligible = nearby_eligible[:100]

    print(f"[Analyze] Nearby eligible (other routes, within radius): "
          f"{len(nearby_eligible)}")

    # ── 5. Profitability — based on assigned route_customers ───────────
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
        "nearby_eligible":      nearby_eligible,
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
    1. Pool = existing route customers + top-50 geo-local eligible (by revenue)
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

    try:
        all_customers = await redash.fetch_customers(
            min_orders=req.min_orders,
            start_date=getattr(req, "after_date", None),
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Redash error: {e}")

    route_id_str = str(req.route_id).strip()
    route_points = route.get("waypoints", [])

    base = [
        c for c in all_customers
        if c["_has_coords"]
        and str(c.get("current_route_id") or "").strip() == route_id_str
    ]

    all_other = [
        c for c in all_customers
        if c["_has_coords"]
        and str(c.get("current_route_id") or "").strip() != route_id_str
    ]

    # BBox filter before top-50 — prevents BLR customers leaking into HYD routes
    geo_filtered = graphhopper.bbox_filter(all_other, route_points, req.radius_km) \
                   if route_points else all_other
    nearby = sorted(geo_filtered, key=lambda x: x["total_revenue"], reverse=True)[:49]

    print(f"[Optimize] route_id='{route_id_str}' → "
          f"{len(base)} base, {len(nearby)} nearby "
          f"(from {len(geo_filtered)} geo-filtered, {len(all_other)} total others)")

    pool = base + nearby
    if not pool:
        raise HTTPException(
            status_code=422,
            detail="No customers available for optimization",
        )

    depot_pt = (
        route_points[0]
        if route_points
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
        if len(indices) <= 2:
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