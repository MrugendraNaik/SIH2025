from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text
from ..db import get_db
from ..models import LocationPing, Alert, AlertKind, AlertStatus
from app.services.geofence import fences_containing_point
from ..services.geofence import fences_containing_point

router = APIRouter()

class LocationIn(BaseModel):
    trip_id: int | None = None
    lat: float
    lon: float
    speed: float | None = None
    elevation: float | None = None

@router.post("")
def post_location(body: LocationIn, db: Session = Depends(get_db)):
    # save ping
    ping = LocationPing(
        trip_id=body.trip_id,
        speed=body.speed,
        elevation=body.elevation,
        geom=f"SRID=4326;POINT({body.lon} {body.lat})"
    )
    db.add(ping)
    db.flush()  # get ID

    # geofence check
    fences = fences_containing_point(db, body.lon, body.lat)
    created_alerts = []
    for f in fences:
        alert = Alert(
          kind=AlertKind.GEOFENCE,
          status=AlertStatus.OPEN,
          trip_id=body.trip_id,
          geom=f"SRID=4326;POINT({body.lon} {body.lat})",
          details={"geofence_id": f["id"], "label": f["label"], "level": f["level"]}
        )

        db.add(alert)
        created_alerts.append({"id": None, "geofence": f})

    db.commit()
    return {
        "ok": True,
        "ping_id": ping.id,
        "geofences_triggered": fences,
        "alerts_created": len(fences)
    }
