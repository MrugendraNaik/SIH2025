# app/routers/osm.py
from fastapi import APIRouter, Query, HTTPException
from app.services.osm_live import fetch_overpass, to_geojson

router = APIRouter(prefix="/osm", tags=["osm"])

@router.get("/zones")
def osm_zones(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius_m: int = Query(2500, ge=200, le=10000)
):
    try:
        restricted = fetch_overpass("restricted", lat, lon, radius_m)
        safe = fetch_overpass("safe", lat, lon, radius_m)
    except Exception as e:
        raise HTTPException(502, f"Overpass error: {e}")

    gjR = to_geojson(restricted.get("elements", []), "RESTRICTED")
    gjS = to_geojson(safe.get("elements", []), "SAFE")
    return {"type": "FeatureCollection", "features": (gjR["features"] + gjS["features"])}
