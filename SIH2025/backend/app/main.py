
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev only
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import riskmap, geofences, locations, alerts
from .routers import osm_zones
app.include_router(osm_zones.router, prefix="/zones", tags=["Zones (OSM Live)"])


app = FastAPI(title="SIH Smart Tourist Safety Backend", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(riskmap.router, prefix="/risk", tags=["Risk Map"])
app.include_router(geofences.router, prefix="/geofences", tags=["Geofences"])
app.include_router(locations.router, prefix="/locations", tags=["Location Pings"])
app.include_router(alerts.router, prefix="/alerts", tags=["Alerts"])

@app.get("/health")
def health():
    return {"status": "ok"}
