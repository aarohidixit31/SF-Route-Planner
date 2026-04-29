"""
CSV Service — loads route data from routes_data.csv
====================================================
Key fix: uses Python's csv.DictReader (not pandas) to preserve
single-quoted waypoint strings that contain commas.

Waypoint format in your CSV (Python repr):
  [{'lat': 17.474491, 'lng': 78.386671, 'sequence': 3}, ...]

Place your file as: backend/routes_data.csv
"""
import ast
import csv as _csv
import json
import os
from typing import Dict, List, Optional

CSV_PATH = os.path.join(os.path.dirname(__file__), "..", "routes_data.csv")
_routes_cache: Optional[List[Dict]] = None

# ── Column alias map ───────────────────────────────────────────────────
COLUMN_ALIASES = {
    "route_id":        ["route_id", "id", "routeid", "route_code", "code"],
    "route_name":      ["route_name", "name", "routename", "route", "title"],
    "city_cd":         ["city_cd", "city", "city_code", "citycd", "zone"],
    "delivery_count":  ["delivery_count", "deliveries", "delivery_cnt",
                        "count", "total_deliveries", "order_count"],
    "monthly_revenue": ["monthly_revenue", "revenue", "monthly_rev",
                        "total_revenue", "rev"],
    "incentive":       ["incentive", "incentive_amount", "bonus", "allowance"],
    "waypoints":       ["waypoints", "waypoint", "route_points", "points",
                        "coordinates", "coords", "stops"],
}


# ── Type helpers ───────────────────────────────────────────────────────

def _safe_float(val, default=None):
    try:
        v = str(val).strip()
        return float(v) if v not in ("", "None", "nan", "null") else default
    except (ValueError, TypeError):
        return default


def _safe_int(val, default=0):
    try:
        v = str(val).strip()
        return int(float(v)) if v not in ("", "None", "nan", "null") else default
    except (ValueError, TypeError):
        return default


def _resolve(row: Dict, key: str, fallback=""):
    """Find value by trying all column aliases for a given internal key."""
    for alias in COLUMN_ALIASES[key]:
        if alias in row:
            v = row[alias]
            if v not in (None, "", "None", "nan"):
                return v
    return fallback


# ── Waypoint parser ────────────────────────────────────────────────────

def _parse_waypoints(raw) -> List[Dict]:
    """
    Parses waypoints supporting 3 formats:

    1. Python repr — single-quoted dicts (YOUR FORMAT in CSV):
       [{'lat': 17.474491, 'lng': 78.386671, 'sequence': 3}, ...]

    2. JSON — standard double-quoted:
       [{"lat": 17.474491, "lng": 78.386671, "sequence": 3}, ...]

    3. Pipe-separated lat,lng pairs:
       17.38,78.48|17.42,78.51
    """
    if not raw or str(raw).strip() in ("", "null", "[]", "None", "nan"):
        return []
    raw = str(raw).strip()

    # ── Format 1: Python repr (single quotes) — your actual format ─────
    try:
        pts = ast.literal_eval(raw)
        if isinstance(pts, list) and pts:
            result = []
            for i, p in enumerate(pts):
                if not isinstance(p, dict):
                    continue
                lat = _safe_float(p.get("lat") or p.get("latitude"))
                lng = _safe_float(p.get("lng") or p.get("longitude"))
                seq = p.get("sequence")
                if lat is not None and lng is not None:
                    result.append({
                        "lat":      lat,
                        "lng":      lng,
                        "sequence": int(seq) if seq is not None else i + 1,
                    })
            if result:
                return sorted(result, key=lambda x: x["sequence"])
    except (ValueError, SyntaxError, TypeError):
        pass

    # ── Format 2: Standard JSON (double quotes) ────────────────────────
    try:
        pts = json.loads(raw)
        if isinstance(pts, list) and pts:
            result = []
            for i, p in enumerate(pts):
                lat = _safe_float(p.get("lat") or p.get("latitude"))
                lng = _safe_float(p.get("lng") or p.get("longitude"))
                if lat is not None and lng is not None:
                    result.append({
                        "lat":      lat,
                        "lng":      lng,
                        "sequence": int(p.get("sequence", i + 1)),
                    })
            if result:
                return sorted(result, key=lambda x: x["sequence"])
    except (json.JSONDecodeError, TypeError):
        pass

    # ── Format 3: Pipe-separated lat,lng ──────────────────────────────
    try:
        parts = [p.strip() for p in raw.split("|") if p.strip()]
        if len(parts) > 1:
            result = []
            for i, part in enumerate(parts):
                coords = part.split(",")
                if len(coords) >= 2:
                    lat = _safe_float(coords[0])
                    lng = _safe_float(coords[1])
                    if lat and lng:
                        result.append({"lat": lat, "lng": lng, "sequence": i + 1})
            if result:
                return result
    except Exception:
        pass

    return []


# ── CSV reader ─────────────────────────────────────────────────────────

def _read_csv_rows(path: str) -> List[Dict]:
    """
    Read CSV using Python's native csv.DictReader.
    Tries multiple encodings. Does NOT use pandas — pandas mangles
    the single-quoted waypoint strings by misreading commas as delimiters.
    """
    encodings = ["utf-8-sig", "utf-8", "cp1252", "latin-1"]
    last_err = None

    for enc in encodings:
        try:
            with open(path, newline="", encoding=enc) as f:
                reader = _csv.DictReader(f)
                rows = list(reader)
            if rows:
                print(f"[CSV Service] ✅ Read {len(rows)} rows (encoding={enc})")
                print(f"[CSV Service] Columns: {list(rows[0].keys())}")
                return rows
        except (UnicodeDecodeError, Exception) as e:
            last_err = e
            continue

    raise ValueError(
        f"Could not decode routes_data.csv.\n"
        f"Last error: {last_err}\n"
        "→ Open in Excel → Save As → CSV UTF-8"
    )


# ── Public API ─────────────────────────────────────────────────────────

def reload_csv() -> List[Dict]:
    """Force reload from disk without restarting the server."""
    global _routes_cache
    _routes_cache = None
    return load_routes()


def load_routes() -> List[Dict]:
    """
    Load and cache routes from routes_data.csv.
    Uses Python csv module to preserve single-quoted waypoint strings.
    """
    global _routes_cache
    if _routes_cache is not None:
        return _routes_cache

    path = os.path.abspath(CSV_PATH)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"routes_data.csv not found at: {path}\n"
            "→ Place your file at: backend/routes_data.csv"
        )

    raw_rows = _read_csv_rows(path)

    # Normalise all column names to lowercase + stripped
    rows = [
        {k.strip().lower(): v for k, v in row.items()}
        for row in raw_rows
    ]

    # Warn about missing critical columns
    all_cols = set(rows[0].keys()) if rows else set()
    for key in ["route_id", "route_name", "waypoints"]:
        if not any(a in all_cols for a in COLUMN_ALIASES[key]):
            print(
                f"[CSV Service] ⚠️  WARNING: No column matched for '{key}'\n"
                f"   Found     : {sorted(all_cols)}\n"
                f"   Expected  : {COLUMN_ALIASES[key]}"
            )

    routes = []
    empty_wpts = 0

    for row in rows:
        route_id = str(_resolve(row, "route_id")).strip()
        if not route_id or route_id in ("None", "nan", ""):
            continue

        wpts = _parse_waypoints(_resolve(row, "waypoints", ""))
        if not wpts:
            empty_wpts += 1

        routes.append({
            "route_id":        route_id,
            "route_name":      str(_resolve(row, "route_name", route_id)).strip(),
            "city_cd":         str(_resolve(row, "city_cd", "")).strip(),
            "delivery_count":  _safe_int(_resolve(row, "delivery_count", 0)),
            "monthly_revenue": _safe_float(_resolve(row, "monthly_revenue"), 0.0),
            "incentive":       _safe_float(_resolve(row, "incentive"), 0.0),
            "waypoints":       wpts,
        })

    total     = len(routes)
    with_wpts = total - empty_wpts
    print(
        f"[CSV Service] ✅ Loaded {total} routes "
        f"({with_wpts} with waypoints, {empty_wpts} without)"
    )
    _routes_cache = routes
    return routes


def get_route_by_id(route_id: str) -> Optional[Dict]:
    """Return a single route by route_id, or None."""
    return next(
        (r for r in load_routes() if r["route_id"] == str(route_id).strip()),
        None,
    )


def get_all_route_ids() -> List[str]:
    return [r["route_id"] for r in load_routes()]