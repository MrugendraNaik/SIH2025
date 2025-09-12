# app/services/osm_live.py
import time
import requests
from typing import Literal, Optional

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# simple in-memory cache
_cache: dict[str, tuple[float, dict]] = {}

def _cache_get(key: str) -> Optional[dict]:
    v = _cache.get(key)
    return v[1] if v and v[0] > time.time() else None

def _cache_put(key: str, data: dict, ttl: int) -> None:
    _cache[key] = (time.time() + ttl, data)

def _overpass_query(kind: Literal["restricted", "safe"], lat: float, lon: float, radius_m: int) -> str:
    if kind == "restricted":
        body = f"""
        (
          way(around:{radius_m},{lat},{lon})["landuse"="military"];
          rel(around:{radius_m},{lat},{lon})["landuse"="military"];
          way(around:{radius_m},{lat},{lon})["military"];
          rel(around:{radius_m},{lat},{lon})["military"];

          way(around:{radius_m},{lat},{lon})["boundary"="protected_area"];
          rel(around:{radius_m},{lat},{lon})["boundary"="protected_area"];
          way(around:{radius_m},{lat},{lon})["leisure"="nature_reserve"];
          rel(around:{radius_m},{lat},{lon})["leisure"="nature_reserve"];

          way(around:{radius_m},{lat},{lon})["aeroway"="aerodrome"];
          rel(around:{radius_m},{lat},{lon})["aeroway"="aerodrome"];
        );
        """
    else:
        body = f"""
        (
          way(around:{radius_m},{lat},{lon})["leisure"~"park|garden"];
          rel(around:{radius_m},{lat},{lon})["leisure"~"park|garden"];

          way(around:{radius_m},{lat},{lon})["tourism"~"attraction|museum|theme_park|zoo"];
          rel(around:{radius_m},{lat},{lon})["tourism"~"attraction|museum|theme_park|zoo"];

          way(around:{radius_m},{lat},{lon})["highway"="pedestrian"]["area"="yes"];
          rel(around:{radius_m},{lat},{lon})["highway"="pedestrian"]["area"="yes"];

          way(around:{radius_m},{lat},{lon})["shop"="mall"]["area"="yes"];
          rel(around:{radius_m},{lat},{lon})["shop"="mall"]["area"="yes"];
        );
        """
    return f"""[out:json][timeout:50]; {body} out tags geom;"""

def fetch_overpass(kind: Literal["restricted", "safe"], lat: float, lon: float, radius_m: int = 2500, cache_ttl: int = 300) -> dict:
    key = f"osm:{kind}:{round(lat,4)}:{round(lon,4)}:{radius_m}"
    cached = _cache_get(key)
    if cached is not None:
        return cached
    q = _overpass_query(kind, lat, lon, radius_m)
    r = requests.post(OVERPASS_URL, data={"data": q}, timeout=60)
    r.raise_for_status()
    data = r.json()
    _cache_put(key, data, cache_ttl)
    return data

def to_geojson(elements: list[dict], level: str) -> dict:
    """
    Convert Overpass 'elements' with 'geometry' to a GeoJSON FeatureCollection of Polygons.
    (We treat each way/relation as a single ring; good enough for demo.)
    """
    feats = []
    for el in elements or []:
        geom = el.get("geometry") or []
        if not geom:
            continue
        ring = [[pt["lon"], pt["lat"]] for pt in geom]
        if not ring:
            continue
        if ring[0] != ring[-1]:
            ring.append(ring[0])

        tags = el.get("tags") or {}
        props = {
            "name": tags.get("name") or tags.get("ref") or tags.get("leisure") or tags.get("landuse") or "Unnamed",
            "level": level,
            "source": "OSM",
            "tags": tags
        }
        feats.append({
            "type": "Feature",
            "properties": props,
            "geometry": {"type": "Polygon", "coordinates": [ring]}
        })
    return {"type": "FeatureCollection", "features": feats}
