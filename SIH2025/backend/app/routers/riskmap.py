
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session
from ..db import get_db

router = APIRouter()

@router.get("/areas")
def get_risk_areas(
    bbox: str | None = Query(default=None, description="minx,miny,maxx,maxy"),
    db: Session = Depends(get_db)
):
    use_bbox = False
    minx = miny = maxx = maxy = 0.0
    if bbox:
        try:
            minx, miny, maxx, maxy = [float(x.strip()) for x in bbox.split(",")]
            use_bbox = True
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid bbox format. Use minx,miny,maxx,maxy")

    q = text("""
    WITH q AS (
        SELECT id, name, risk_score, reason, updated_at,
               ST_AsGeoJSON(geom)::json AS geom
        FROM risk_polygons
        WHERE (:use_bbox = false)
           OR (geom && ST_MakeEnvelope(:minx,:miny,:maxx,:maxy, 4326))
    )
    SELECT json_build_object(
      'type','FeatureCollection',
      'features', COALESCE(json_agg(json_build_object(
          'type','Feature',
          'geometry', q.geom,
          'properties', json_build_object(
              'id', id,
              'area_name', name,
              'risk_score', risk_score,
              'reason', reason,
              'updated_at', to_char(updated_at, 'YYYY-MM-DD')
          )
      )), '[]'::json)
    ) AS fc
    FROM q;
    """)
    row = db.execute(q, {
        "use_bbox": use_bbox,
        "minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy
    }).first()
    return row[0]
