"""
GraphHopper Service — road distance calculations and distance matrices
"""
import asyncio
import httpx
import os
import math
from typing import List, Dict

GRAPHHOPPER_BASE  = os.getenv("GRAPHHOPPER_BASE_URL", "https://graphhopper.com")
GH_API_KEY        = os.getenv("GRAPHHOPPER_API_KEY", "3a589af0-8183-42e9-9845-c4ca68557437")
GH_TIMEOUT_ROUTE  = 12.0
GH_TIMEOUT_MATRIX = 60.0
GH_CONCURRENCY    = int(os.getenv("GH_CONCURRENCY", "5"))        # free tier ~5 req/s
GH_HAVERSINE_ONLY = os.getenv("GH_HAVERSINE_ONLY", "false").lower() == "true"


class GraphHopperService:
    def __init__(self):
        self.base_url = GRAPHHOPPER_BASE.rstrip("/")
        self.api_key  = GH_API_KEY
        # ✅ Single persistent client — reuses TCP connections across all calls
        self._client  = httpx.AsyncClient(timeout=GH_TIMEOUT_ROUTE)
        # ✅ Rate-limit guard — free tier: max 5 req/s
        self._sem     = asyncio.Semaphore(GH_CONCURRENCY)

    async def close(self):
        """Call on app shutdown to clean up the persistent HTTP client."""
        await self._client.aclose()

    def _qp(self) -> Dict:
        """Cloud API key param — empty dict for self-hosted."""
        return {"key": self.api_key} if self.api_key else {}

    # ── Spatial pre-filter ─────────────────────────────────────────────

    @staticmethod
    def bbox_filter(
        customers: list,
        route_points: list,
        radius_km: float,
    ) -> list:
        """
        Fast O(n) bounding box pre-filter.
        Eliminates customers clearly outside the route's geography
        before any GraphHopper or Haversine call.
        Prevents BLR customers leaking into HYD route analysis.
        """
        if not route_points:
            return customers

        lat_margin = radius_km / 111.0   # 1° lat ≈ 111 km
        lng_margin = radius_km / 94.0    # 1° lng ≈ 94 km at ~17°N (Hyderabad)

        min_lat = min(p["lat"] for p in route_points) - lat_margin
        max_lat = max(p["lat"] for p in route_points) + lat_margin
        min_lng = min(p["lng"] for p in route_points) - lng_margin
        max_lng = max(p["lng"] for p in route_points) + lng_margin

        filtered = [
            c for c in customers
            if min_lat <= c["latitude"]  <= max_lat
            and min_lng <= c["longitude"] <= max_lng
        ]
        print(f"[GH] BBox filter: {len(customers)} → {len(filtered)} customers "
              f"(radius={radius_km}km, bbox lat={min_lat:.3f}–{max_lat:.3f} "
              f"lng={min_lng:.3f}–{max_lng:.3f})")
        return filtered

    # ── Point-to-point ─────────────────────────────────────────────────

    async def road_distance(
        self,
        from_lat: float, from_lon: float,
        to_lat:   float, to_lon:   float,
    ) -> float:
        """
        Returns road distance in km.
        - Skips API call if GH_HAVERSINE_ONLY=true (use when quota exhausted)
        - Falls back to Haversine on any error
        """
        if abs(from_lat - to_lat) < 1e-6 and abs(from_lon - to_lon) < 1e-6:
            return 0.0

        # ✅ Bypass GH entirely when quota is exhausted — set GH_HAVERSINE_ONLY=true
        if GH_HAVERSINE_ONLY:
            return self._haversine_km(from_lat, from_lon, to_lat, to_lon)

        async with self._sem:  # ✅ rate-limit: max GH_CONCURRENCY parallel calls
            try:
                params = {
                    **self._qp(),
                    "point":        [f"{from_lat},{from_lon}", f"{to_lat},{to_lon}"],
                    "profile":      "car",
                    "calc_points":  "false",
                    "instructions": "false",
                }
                resp = await self._client.get(
                    f"{self.base_url}/api/1/route",
                    params=params,
                )
                if resp.status_code == 200:
                    paths = resp.json().get("paths", [])
                    if paths:
                        return paths[0]["distance"] / 1000
                else:
                    print(f"[GH] road_distance HTTP {resp.status_code}: {resp.text[:120]}")
            except Exception as e:
                print(f"[GH] road_distance failed: {e} — Haversine fallback")

        return self._haversine_km(from_lat, from_lon, to_lat, to_lon)

    # ── Route total distance ────────────────────────────────────────────

    async def route_total_distance(self, waypoints: List[Dict]) -> float:
        """
        Returns total road distance in km for a list of waypoints.
        Splits into 90-point chunks (GH Cloud limit is 100).
        Falls back to pairwise Haversine on error.
        """
        if len(waypoints) < 2:
            return 0.0

        if GH_HAVERSINE_ONLY:
            return sum(
                self._haversine_km(
                    waypoints[i]["lat"], waypoints[i]["lng"],
                    waypoints[i+1]["lat"], waypoints[i+1]["lng"],
                )
                for i in range(len(waypoints) - 1)
            )

        CHUNK_SIZE = 90
        if len(waypoints) <= CHUNK_SIZE:
            return await self._route_chunk(waypoints)

        total = 0.0
        for i in range(0, len(waypoints) - 1, CHUNK_SIZE - 1):
            chunk = waypoints[i: i + CHUNK_SIZE]
            if len(chunk) < 2:
                break
            total += await self._route_chunk(chunk)
        return total

    async def _route_chunk(self, waypoints: List[Dict]) -> float:
        """Single GH /route call for up to 90 waypoints."""
        try:
            points = [f"{w['lat']},{w['lng']}" for w in waypoints]
            params = {
                **self._qp(),
                "point":        points,
                "profile":      "car",
                "calc_points":  "false",
                "instructions": "false",
            }
            resp = await self._client.get(
                f"{self.base_url}/api/1/route",
                params=params,
                timeout=GH_TIMEOUT_MATRIX,
            )
            if resp.status_code == 200:
                paths = resp.json().get("paths", [])
                if paths:
                    return paths[0]["distance"] / 1000
            else:
                print(f"[GH] route_chunk HTTP {resp.status_code}: {resp.text[:120]}")
        except Exception as e:
            print(f"[GH] route_chunk failed: {e} — Haversine fallback")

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
        Returns NxN road distance matrix in meters.
        Falls back to Haversine matrix if > 50 locations or GH fails.
        """
        n = len(locations)

        if GH_HAVERSINE_ONLY or n > 50:
            if n > 50:
                print(f"[GH] Matrix {n} > 50 — Haversine matrix (GH Cloud limit)")
            return self._haversine_matrix(locations)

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
            resp = await self._client.post(
                f"{self.base_url}/api/1/matrix",
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=GH_TIMEOUT_MATRIX,
            )
            if resp.status_code == 200:
                matrix = resp.json().get("distances")
                if matrix:
                    print(f"[GH] ✅ Matrix {n}×{n} from GraphHopper")
                    return matrix
            else:
                print(f"[GH] matrix HTTP {resp.status_code}: {resp.text[:120]}")
        except Exception as e:
            print(f"[GH] matrix failed: {e} — Haversine matrix")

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
                    ) * 1000  # km → meters
        return m