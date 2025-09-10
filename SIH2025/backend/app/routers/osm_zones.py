# backend/app/routers/osm_zones.py
import time, json, requests
from fastapi import APIRouter, HTTPException, Query
from typing import Optional, Literal

router = APIRouter()

# super-light in-memory cache to avoid hammering Overpass (TTL seconds)
_cache: dict[str, tuple[float, dict]] = {}

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

def _cache_get(key: str, ttl: int):
    now = time.time()
    v = _cache.get(key)
    if v and v[0] > now:
        return v[1]
    return None

def _cache_put(key: str, data: dict, ttl: int):
    _cache[key] = (time.time() + ttl, data)

def _bbox_clause(bbox: str) -> str:
    # bbox format: minlon,minlat,maxlon,maxlat (Leaflet/Mapbox style)
    # Overpass expects: south,west,north,east => minlat,minlon,maxlat,maxlon
    try:
        minlon, minlat, maxlon, maxlat = [float(x.strip()) for x in bbox.split(",")]
    except Exception:
        raise HTTPException(400, "bbox must be 'minlon,minlat,maxlon,maxlat'")
    return f"({minlat},{minlon},{maxlat},{maxlon})"

def _area_clause(city: str) -> str:
    # Resolve city name to an Overpass area (fuzzy matches fine for demo)
    # Priority: city → state_capital → town
    return f"""
      area[name="{city}"][place~"city|state_capital|town",i]->.a;
      area[name="{city}"][boundary=administrative]->.b;
      (.a;.b;)->.searchArea;
    """

def _query_restricted(area_selector: str, bbox_selector: Optional[str]) -> str:
    sel = f"(area.searchArea)" if area_selector else _bbox_clause(bbox_selector)  # raises if bad bbox
    # military + protected areas + airports secured zones (simplified)
    return f"""
    [out:json][timeout:60];
    {'(' + _area_clause(area_selector) + ')' if area_selector else ''}
    (
      way{sel}["landuse"="military"];
      rel{sel}["landuse"="military"];
      way{sel}["military"];
      rel{sel}["military"];
      way{sel}["boundary"="protected_area"];
      rel{sel}["boundary"="protected_area"];
      way{sel}["leisure"="nature_reserve"];
      rel{sel}["leisure"="nature_reserve"];
      way{sel}["aeroway"="aerodrome"];    /* often fenced, treated as restricted-ish */
      rel{sel}["aeroway"="aerodrome"];
    );
    out tags geom;
    """

def _query_safe(area_selector: str, bbox_selector: Optional[str]) -> str:
    sel = f"(area.searchArea)" if area_selector else _bbox_clause(bbox_selector)
    # tourist-friendly zones: attractions, pedestrian plazas, parks, malls
    return f"""
    [out:json][timeout:60];
    {'(' + _area_clause(area_selector) + ')' if area_selector else ''}
    (
      way{sel}["tourism"~"attraction|museum|theme_park|zoo"];
      rel{sel}["tourism"~"attraction|museum|theme_park|zoo"];
      way{sel}["highway"="pedestrian"]["area"="yes"];
      rel{sel}["highway"="pedestrian"]["area"="yes"];
      way{sel}["leisure"~"park|garden"];
      rel{sel}["leisure"~"park|garden"];
      way{sel}["shop"="mall"]["area"="yes"];
      rel{sel}["shop"="mall"]["area"="yes"];
    );
    out tags geom;
    """

def _to_feature(el: dict, level: str) -> Optional[dict]:
    """Convert Overpass element to a GeoJSON Feature with Polygon/MultiPolygon when possible.
       Falls back to LineString if area can’t be inferred (rare in these filters)."""
    tags = el.get("tags", {}) or {}
    coords = el.get("geometry") or []
    if not coords:
        return None

    # Overpass returns 'geometry' as list of dicts: {"lat":..., "lon":...}
    ring = [[pt["lon"], pt["lat"]] for pt in coords]

    # If first==last, assume polygon; else, try to close it
    if ring[0] != ring[-1]:
        ring.append(ring[0])

    geom = {
        "type": "Polygon",
        "coordinates": [ring]
    }

    label = tags.get("name") or tags.get("ref") or (tags.get("leisure") or tags.get("landuse") or tags.get("boundary") or "Unnamed")
    props = {
        "osm_id": el.get("id"),
        "label": label,
        "level": level,  # "RESTRICTED" or "SAFE"
        "source": "OSM/Overpass",
        "tags": tags
    }
    return {"type": "Feature", "properties": props, "geometry": geom}

def _fetch_overpass(query: str) -> dict:
    r = requests.post(OVERPASS_URL, data={"data": query}, timeout=60)
    if r.status_code != 200:
        raise HTTPException(r.status_code, f"Overpass error: {r.text[:400]}")
    return r.json()

def _to_feature_collection(data: dict, level: str) -> dict:
    feats = []
    for el in data.get("elements", []):
        try:
            f = _to_feature(el, level)
            if f:
                feats.append(f)
        except Exception:
            continue
    return {"type": "FeatureCollection", "features": feats}

@router.get("/osm/restricted", summary="Restricted zones from OpenStreetMap (live)")
def osm_restricted(
    city: Optional[str] = Query(None, description="City name (e.g., 'Mumbai'). If omitted, bbox is required."),
    bbox: Optional[str] = Query(None, description="minlon,minlat,maxlon,maxlat"),
    cache_ttl: int = Query(300, ge=0, le=3600)
):
    if not city and not bbox:
        raise HTTPException(400, "Provide either city or bbox")
    cache_key = f"restricted:{city or ''}:{bbox or ''}"
    cached = _cache_get(cache_key, cache_ttl)
    if cached:
        return cached
    q = _query_restricted(city or "", bbox)
    data = _fetch_overpass(q)
    fc = _to_feature_collection(data, level="RESTRICTED")
    _cache_put(cache_key, fc, cache_ttl)
    return fc

@router.get("/osm/safe", summary="Tourist-friendly/safe zones from OpenStreetMap (live)")
def osm_safe(
    city: Optional[str] = Query(None, description="City name (e.g., 'Mumbai'). If omitted, bbox is required."),
    bbox: Optional[str] = Query(None, description="minlon,minlat,maxlon,maxlat"),
    cache_ttl: int = Query(300, ge=0, le=3600)
):
    if not city and not bbox:
        raise HTTPException(400, "Provide either city or bbox")
    cache_key = f"safe:{city or ''}:{bbox or ''}"
    cached = _cache_get(cache_key, cache_ttl)
    if cached:
        return cached
    q = _query_safe(city or "", bbox)
    data = _fetch_overpass(q)
    fc = _to_feature_collection(data, level="SAFE")
    _cache_put(cache_key, fc, cache_ttl)
    return fc
