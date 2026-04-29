"""
GraphHopper Service — road distance calculations and distance matrices
"""
import httpx
import os
import math
from typing import List, Dict

GRAPHHOPPER_BASE = os.getenv("GRAPHHOPPER_BASE_URL", "http://localhost:8989")
GH_API_KEY = os.getenv("GRAPHHOPPER_API_KEY", "")


class GraphHopperService:
    def __init__(self):
        self.base_url = GRAPHHOPPER_BASE.rstrip("/")
        self.api_key  = GH_API_KEY

    def _qp(self) -> Dict:
        """Cloud API key param — empty dict for self-hosted."""
        return {"key": self.api_key} if self.api_key else {}

    # ── Point-to-point ─────────────────────────────────────────────────

    async def road_distance(
        self,
        from_lat: float, from_lon: float,
        to_lat:   float, to_lon:   float,
    ) -> float:
        """Returns road distance in km. Falls back to Haversine on error."""
        try:
            params = {
                **self._qp(),
                "point":        [f"{from_lat},{from_lon}", f"{to_lat},{to_lon}"],
                "profile":      "car",
                "calc_points":  "false",
                "instructions": "false",
            }
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.get(f"{self.base_url}/route", params=params)
                resp.raise_for_status()
                paths = resp.json().get("paths", [])
                if paths:
                    return paths[0]["distance"] / 1000
        except Exception:
            pass
        return self._haversine_km(from_lat, from_lon, to_lat, to_lon)

    # ── Route total distance ────────────────────────────────────────────

    async def route_total_distance(self, waypoints: List[Dict]) -> float:
        """
        waypoints: [{"lat": ..., "lng": ...}, ...]
        Returns total road distance in km.
        Falls back to summed pairwise Haversine on error.
        """
        if len(waypoints) < 2:
            return 0.0
        try:
            points = [f"{w['lat']},{w['lng']}" for w in waypoints]
            params = {
                **self._qp(),
                "point":        points,
                "profile":      "car",
                "calc_points":  "false",
                "instructions": "false",
            }
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(f"{self.base_url}/route", params=params)
                resp.raise_for_status()
                paths = resp.json().get("paths", [])
                if paths:
                    return paths[0]["distance"] / 1000
        except Exception:
            pass
        # Fallback
        total = 0.0
        for i in range(len(waypoints) - 1):
            total += self._haversine_km(
                waypoints[i]["lat"],   waypoints[i]["lng"],
                waypoints[i+1]["lat"], waypoints[i+1]["lng"],
            )
        return total

    # ── Distance matrix ────────────────────────────────────────────────

    async def distance_matrix(self, locations: List[Dict]) -> List[List[float]]:
        """
        locations: [{"lat": ..., "lng": ...}, ...]
        Returns NxN matrix of road distances in meters.
        Falls back to Haversine matrix if GH Matrix API fails.
        """
        # GraphHopper Matrix API expects [longitude, latitude] arrays
        points_array = [[loc["lng"], loc["lat"]] for loc in locations]
        payload: Dict = {
            "from_points": points_array,
            "to_points":   points_array,
            "profile":     "car",
            "out_arrays":  ["distances"],
        }
        if self.api_key:
            payload["key"] = self.api_key

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{self.base_url}/matrix",
                    json=payload,
                    headers={"Content-Type": "application/json"},
                )
                resp.raise_for_status()
                matrix = resp.json().get("distances")
                if matrix:
                    return matrix
        except Exception:
            pass

        return self._haversine_matrix(locations)

    # ── Haversine helpers ──────────────────────────────────────────────

    @staticmethod
    def _haversine_km(lat1, lon1, lat2, lon2) -> float:
        R = 6371.0
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat / 2) ** 2 +
             math.cos(math.radians(lat1)) *
             math.cos(math.radians(lat2)) *
             math.sin(dlon / 2) ** 2)
        return R * 2 * math.asin(math.sqrt(max(0.0, a)))

    def _haversine_matrix(self, locations: List[Dict]) -> List[List[float]]:
        n = len(locations)
        m = [[0.0] * n for _ in range(n)]
        for i in range(n):
            for j in range(n):
                if i != j:
                    m[i][j] = self._haversine_km(
                        locations[i]["lat"], locations[i]["lng"],
                        locations[j]["lat"], locations[j]["lng"],
                    ) * 1000  # convert km → me
        return m