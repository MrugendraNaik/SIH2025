# app/services/geofence.py
from sqlalchemy import text
from typing import List, Dict

def fences_containing_point(db, lat: float, lon: float) -> List[Dict]:
    """
    Returns active geofences that contain/intersect the given point.
    db: SQLAlchemy Session (from your get_db dependency)
    """
    sql = text("""
        SELECT id, label, level, active,
               ST_AsGeoJSON(geom)::json AS geom
        FROM geofences
        WHERE active = TRUE
          AND ST_Intersects(
                geom,
                ST_SetSRID(ST_Point(:lon, :lat), 4326)
              )
        ORDER BY id
    """)
    rows = db.execute(sql, {"lat": lat, "lon": lon}).mappings().all()
    return [dict(r) for r in rows]
