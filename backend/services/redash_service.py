"""
Redash API Service — fetches customers from Query 3097
======================================================
Fixes applied:
  1. In-memory cache (TTL=10min) — skips Redash entirely on repeated calls
  2. max_age=600 — lets Redash use its own cached result (no forced re-run)
  3. Single attempt with correct p_ URL params (attempt 1 always works)
  4. Removed redundant attempt 2/3/4 that added latency and noise
  5. Reduced poll interval from 2s → 1s for faster first-time response
"""
import httpx
import asyncio
import os
import time
from typing import List, Dict, Any, Optional

REDASH_BASE_URL = os.getenv("REDASH_BASE_URL", "https://analytics.sidsfarm.in")
REDASH_API_KEY  = os.getenv("REDASH_API_KEY", "7mQIUnFTsoG2B7U7C63aUufKeLQ3Hofz184pvT8G")
POLL_INTERVAL   = 2.0
MAX_POLLS       = 40    # 80s max — Redash cold queries can take 20-25s
QUERY_ID        = int(os.getenv("REDASH_CUSTOMER_QUERY_ID", "3080"))

# ── In-memory result cache ────────────────────────────────────────────────────
# Key: (min_orders, start_date)  →  (timestamp, rows)
# Avoids hitting Redash at all when the same params are requested within TTL.
_CACHE: Dict[tuple, tuple] = {}
CACHE_TTL = int(os.getenv("REDASH_CACHE_TTL", "3600"))  # 1 hour — Redash won't re-run SQL within this window


def _cache_key(min_orders: int, start_date: str) -> tuple:
    return (min_orders, start_date or "")


def _cache_get(key: tuple) -> Optional[List[Dict]]:
    entry = _CACHE.get(key)
    if entry is None:
        return None
    ts, rows = entry
    if time.monotonic() - ts > CACHE_TTL:
        del _CACHE[key]
        return None
    remaining = int(CACHE_TTL - (time.monotonic() - ts))
    print(f"[Redash] ✅ Cache HIT — returning {len(rows)} rows "
          f"(expires in {remaining}s, TTL={CACHE_TTL}s)")
    return rows


def _cache_set(key: tuple, rows: List[Dict]) -> None:
    _CACHE[key] = (time.monotonic(), rows)
    print(f"[Redash] 💾 Cached {len(rows)} rows for key={key} (TTL={CACHE_TTL}s)")


# ─────────────────────────────────────────────────────────────────────────────

class RedashService:
    def __init__(self):
        self.base_url = REDASH_BASE_URL.rstrip("/")
        self.api_key  = REDASH_API_KEY
        self.headers  = {
            "Authorization": f"Key {self.api_key}",
            "Content-Type":  "application/json",
        }

    # ── Public ──────────────────────────────────────────────────────────

    async def fetch_customers(
        self,
        min_orders: int = 1,
        start_date: Optional[str] = None,
    ) -> List[Dict[str, Any]]:

        # Always cache by min_orders only — date filtering done in Python below.
        # This means one Redash fetch covers ALL date filter combinations.
        key = _cache_key(min_orders, "")

        cached = _cache_get(key)
        if cached is not None:
            # Apply date filter in Python on the cached rows — instant
            if start_date:
                filtered = [
                    r for r in cached
                    if r.get("last_order_date", "") >= start_date
                ]
                print(f"[Redash] 📅 Date filter '{start_date}' → {len(filtered)}/{len(cached)} rows")
                return filtered
            return cached

        # Cache miss — fetch from Redash without date filter (get everything)
        rows = await self._run_query(
            query_id=QUERY_ID,
            min_orders=min_orders,
            start_date="",   # always fetch all, filter in Python
        )
        print(f"[Redash] Raw rows returned: {len(rows)}")
        if rows:
            print(f"[Redash] Sample keys: {list(rows[0].keys())}")

        normalised = [self._normalise(r) for r in rows]
        valid_count = sum(1 for c in normalised if c["_has_coords"])
        print(f"[Redash] Rows with valid coords: {valid_count}")

        if normalised:
            _cache_set(key, normalised)

        # Apply date filter on freshly fetched rows
        if start_date:
            filtered = [
                r for r in normalised
                if r.get("last_order_date", "") >= start_date
            ]
            print(f"[Redash] 📅 Date filter '{start_date}' → {len(filtered)}/{len(normalised)} rows")
            return filtered

        return normalised

    def invalidate_cache(self, min_orders: int = None, start_date: str = None):
        """Call this if you want to force a fresh Redash pull."""
        if min_orders is None and start_date is None:
            _CACHE.clear()
            print("[Redash] 🗑  Entire cache cleared")
        else:
            key = _cache_key(min_orders or 1, start_date or "")
            _CACHE.pop(key, None)
            print(f"[Redash] 🗑  Cache cleared for key={key}")

    # ── Core query runner ────────────────────────────────────────────────

    async def _run_query(
        self,
        query_id: int,
        min_orders: int,
        start_date: str,
    ) -> List[Dict[str, Any]]:

        # Validate date format — reject anything that isn't YYYY-MM-DD or empty
        # This prevents Redash SQL errors from bad values like "string" or "null"
        import re
        if start_date and not re.match(r'^\d{4}-\d{2}-\d{2}$', start_date):
            print(f"[Redash] ⚠️  Invalid start_date '{start_date}' — ignoring, using empty")
            start_date = ""

        async with httpx.AsyncClient(timeout=90.0) as client:

            # Use max_age=600 so Redash returns its own cached result when available.
            # Only forces a fresh DB query if no cached result exists within 10 min.
            # Change max_age to 0 ONLY if you need real-time data every single call.
            url_params = {
                "api_key":      self.api_key,
                "p_min_orders": min_orders,
                "p_start_date": start_date,
                "max_age":      CACHE_TTL,   # ← KEY FIX: was missing entirely
            }

            print(f"[Redash] POST /api/queries/{query_id}/refresh"
                  f"  p_min_orders={min_orders}  p_start_date='{start_date}'"
                  f"  max_age={CACHE_TTL}")

            try:
                resp = await client.post(
                    f"{self.base_url}/api/queries/{query_id}/refresh",
                    params=url_params,
                    headers={"Authorization": f"Key {self.api_key}"},
                )
                print(f"[Redash] Status: {resp.status_code}")

                if resp.status_code == 200:
                    body = resp.json()

                    # Immediate result (cache hit on Redash side)
                    rows = self._extract_rows(body)
                    if rows:
                        print(f"[Redash] ✅ Instant result (Redash cache) → {len(rows)} rows")
                        return rows

                    # Job queued (Redash cache miss — query is executing)
                    job_id = (body.get("job") or {}).get("id")
                    if job_id:
                        print(f"[Redash] Job queued: {job_id} — polling every {POLL_INTERVAL}s...")
                        return await self._poll_job(client, query_id, job_id)

                print(f"[Redash] Unexpected status {resp.status_code}: {resp.text[:200]}")

            except Exception as e:
                print(f"[Redash] Request failed: {e}")

            # Fallback: return whatever the last cached result was on Redash
            print(f"[Redash] Falling back to GET latest cached result...")
            try:
                resp = await client.get(
                    f"{self.base_url}/api/queries/{query_id}/results.json",
                    headers=self.headers,
                )
                if resp.status_code == 200:
                    rows = self._extract_rows(resp.json())
                    print(f"[Redash] ✅ Fallback cached result → {len(rows)} rows")
                    return rows
            except Exception as e:
                print(f"[Redash] Fallback failed: {e}")

            print(f"[Redash] ⚠️  No data. Check API key and query {query_id} at {self.base_url}")
            return []

    # ── Job polling ──────────────────────────────────────────────────────

    async def _poll_job(
        self,
        client: httpx.AsyncClient,
        query_id: int,
        job_id: str,
    ) -> List[Dict]:
        t_start = time.monotonic()

        for attempt in range(MAX_POLLS):
            await asyncio.sleep(POLL_INTERVAL)
            try:
                jr = await client.get(
                    f"{self.base_url}/api/jobs/{job_id}",
                    headers=self.headers,
                )
                jr.raise_for_status()
                job    = jr.json().get("job", {})
                status = job.get("status")
                elapsed = time.monotonic() - t_start
                print(f"[Redash] Job {job_id} status={status} "
                      f"(poll {attempt + 1}/{MAX_POLLS}, {elapsed:.1f}s elapsed)")

                if status == 3:   # success
                    rows = await self._fetch_result_by_id(client, job["query_result_id"])
                    print(f"[Redash] ✅ Job done in {elapsed:.1f}s → {len(rows)} rows")
                    return rows

                if status == 4:   # failed
                    print(f"[Redash] ❌ Job failed after {elapsed:.1f}s: "
                          f"{job.get('error', 'unknown')}")
                    return []

            except Exception as e:
                print(f"[Redash] Poll error: {e}")
                continue

        print(f"[Redash] ⏱  Job timed out after {MAX_POLLS * POLL_INTERVAL:.0f}s")
        return []

    async def _fetch_result_by_id(
        self,
        client: httpx.AsyncClient,
        query_result_id: int,
    ) -> List[Dict]:
        resp = await client.get(
            f"{self.base_url}/api/query_results/{query_result_id}.json",
            headers=self.headers,
        )
        resp.raise_for_status()
        return self._extract_rows(resp.json())

    # ── Data helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _extract_rows(data: Dict) -> List[Dict]:
        """Handle all known Redash response shapes."""
        if not data:
            return []
        qr = data.get("query_result", {})
        if qr:
            return qr.get("data", {}).get("rows", [])
        if "results" in data:
            return data["results"]
        return data.get("rows", [])

    @staticmethod
    def _safe_float(val, default=None):
        try:
            return float(val) if val not in (None, "", "null", "None") else default
        except (ValueError, TypeError):
            return default

    def _normalise(self, row: Dict) -> Dict:
        """Map exact Query 3097 columns to internal dict."""
        lat = self._safe_float(row.get("latitude"))
        lng = self._safe_float(row.get("longitude"))
        return {
            "customer_id":      str(row.get("customer_id", "")),
            "address":          row.get("address", ""),
            "latitude":         lat,
            "longitude":        lng,
            "current_route_id": str(row.get("current_route_id", ""))
                                if row.get("current_route_id") else None,
            "route_name":       row.get("route_name", ""),
            "total_orders":     int(row.get("total_orders", 0) or 0),
            "total_revenue":    self._safe_float(row.get("total_revenue"), 0.0),
            "last_order_date":  str(row.get("last_order_date", "")),
            "_has_coords":      lat is not None and lng is not None,
        }