from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Alert, AlertKind, AlertStatus
from ..services.geofence import nearest_units

router = APIRouter()

class PanicIn(BaseModel):
    trip_id: int | None = None
    lat: float
    lon: float

@router.post("/panic")
def panic(body: PanicIn, db: Session = Depends(get_db)):
    # create alert
    alert = Alert(
        kind=AlertKind.PANIC,
        status=AlertStatus.OPEN,
        trip_id=body.trip_id,
        geom=f"SRID=4326;POINT({body.lon} {body.lat})",
        details={"source": "user-panic"}
    )
    db.add(alert)
    db.flush()

    units = nearest_units(db, body.lon, body.lat, radius_m=15000, limit=3)
    db.commit()
    return {"alert_id": alert.id, "nearest_units": units}

@router.get("")
def list_alerts(db: Session = Depends(get_db)):
    q = db.query(Alert).order_by(Alert.created_at.desc()).limit(100).all()
    # minimal serialization
    out = []
    for a in q:
        out.append({
            "id": a.id,
            "kind": a.kind.value,
            "status": a.status.value,
            "created_at": a.created_at.isoformat(),
            "trip_id": a.trip_id,
            "details": a.details
        })
    return {"alerts": out}
