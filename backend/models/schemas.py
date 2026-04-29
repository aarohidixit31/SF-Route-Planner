from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any


class RouteAnalysisRequest(BaseModel):
    route_id:   str
    radius_km:  float        = Field(5.0, gt=0, description="Road radius in km")
    min_orders: int          = Field(1, ge=1)
    after_date: Optional[str] = None   # YYYY-MM-DD → passed to Redash as start_date


class ProfitabilityData(BaseModel):
    route_cost:     float
    fuel_cost:      float
    cost_per_order: float
    total_revenue:  float
    profit:         float
    status:         str   # profitable | borderline | loss


class RouteAnalysisResponse(BaseModel):
    route_id:             str
    route_name:           str
    waypoints:            List[Dict[str, float]]
    on_route_customers:   List[Dict[str, Any]]
    off_route_customers:  List[Dict[str, Any]]
    nearby_eligible:      List[Dict[str, Any]]   # ← added
    profitability:        Dict[str, Any]
    total_distance_km:    float
    route_customer_count: int                    # ← added


class OptimizeRouteRequest(BaseModel):
    route_id:   str
    num_routes: int          = Field(3, ge=1, le=5)
    radius_km:  float        = Field(5.0, gt=0, description="Road radius in km")  # ← added
    min_orders: int          = Field(1, ge=1)
    after_date: Optional[str] = None             # ← added


class OptimizeRouteResponse(BaseModel):
    route_id:         str
    route_name:       str                        # ← added
    optimized_routes: List[Dict[str, Any]]