"""
Profitability Service
=====================
Formula (daily basis):
  Fuel Cost       = 2  ×  total_distance_km
  Daily Fixed     = (8000 + incentive + 9000÷7) ÷ 30
  Route Cost      = Daily Fixed + Fuel Cost
  Cost per Order  = Route Cost ÷ total_orders
  Profit          = total_revenue - Route Cost

Colour classification:
  profit  >  500 → profitable  (green  polyline on map)
  0 ≤ profit ≤ 500 → borderline (yellow polyline)
  profit  <  0   → loss        (red    polyline)
"""
from typing import Dict, Any


class ProfitabilityService:
    FUEL_RATE_PER_KM  = 2.0        # ₹ per km
    BASE_SALARY       = 8000.0     # ₹ per month
    WEEKLY_ALLOWANCE  = 9000.0     # ₹ per week  (÷7 → daily)
    WORKING_DAYS      = 30

    THRESHOLD_GREEN   = 500.0      # profit > this → profitable
    THRESHOLD_YELLOW  = 0.0        # profit ≥ this → borderline

    def calculate(
        self,
        total_distance_km: float,
        total_orders:      int,
        total_revenue:     float,
        incentive:         float = 0.0,
    ) -> Dict[str, Any]:
        fuel_cost    = self.FUEL_RATE_PER_KM * total_distance_km
        daily_fixed  = (
            self.BASE_SALARY + incentive + (self.WEEKLY_ALLOWANCE / 7)
        ) / self.WORKING_DAYS
        route_cost    = daily_fixed + fuel_cost
        cost_per_order = (route_cost / total_orders) if total_orders > 0 else route_cost
        profit         = total_revenue - route_cost

        if profit > self.THRESHOLD_GREEN:
            status, color = "profitable", "green"
        elif profit >= self.THRESHOLD_YELLOW:
            status, color = "borderline", "yellow"
        else:
            status, color = "loss", "red"

        return {
            "route_cost":       round(route_cost,      2),
            "fuel_cost":        round(fuel_cost,        2),
            "daily_fixed_cost": round(daily_fixed,      2),
            "cost_per_order":   round(cost_per_order,   2),
            "total_revenue":    round(total_revenue,    2),
            "profit":           round(profit,           2),
            "total_orders":     total_orders,
            "status":           status,
            "color":            color,
        }