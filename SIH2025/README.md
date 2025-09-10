
# SIH Smart Tourist Safety – Backend (FastAPI + PostGIS)

This is a **ready-to-run backend** that powers:
- **/risk/areas** → GeoJSON FeatureCollection of safe/caution/unsafe polygons + reasons
- **/geofences** → GeoJSON FeatureCollection of active geofences

It includes:
- Docker Compose with **Postgres + PostGIS**
- FastAPI app
- SQLAlchemy + GeoAlchemy2 models
- Seed **GeoJSON** polygons
- ETL loader to import GeoJSON → PostGIS

> You can wire this to your Figma/frontend right away.


## 0) Prereqs
- Docker Desktop (Windows/Mac/Linux)
- (Optional) `make`, `psql` if you prefer local CLI

## 1) Clone and boot
```bash
docker compose up --build
```
This spins up:
- `db` on **localhost:5432** (user: postgres / pass: postgres)
- `api` at **http://localhost:8000**

Health check:
```
http://localhost:8000/health
```

## 2) Seed demo polygons (risk + geofences)
Open a second terminal:
```bash
# Exec into the API container to run the ETL
docker compose exec api python scripts/etl_load_geojson.py
```
You should see:
```
Inserted X risk polygons.
Inserted Y geofences.
```

## 3) Try the endpoints

**Risk areas** (entire collection):
```
GET http://localhost:8000/risk/areas
```

**Risk areas** (with bounding box filter, format: minx,miny,maxx,maxy):
```
GET http://localhost:8000/risk/areas?bbox=72.80,18.90,72.87,19.09
```

**Geofences** (entire collection):
```
GET http://localhost:8000/geofences
```

**Geofences** (with bbox):
```
GET http://localhost:8000/geofences?bbox=72.80,18.90,72.87,19.09
```

> Responses are valid **GeoJSON FeatureCollections** and ready for Leaflet/Mapbox pop-ups.
Properties include `area_name/risk_score/reason/updated_at` for risk areas, and `label/level/active` for geofences.

## 4) Bring your own data later
Replace files in `data/seed/` with your own **GeoJSON**:
- `data/seed/risk_polygons.geojson`
- `data/seed/geofences.geojson`

Then re-run:
```bash
docker compose exec api python scripts/etl_load_geojson.py
```

## 5) Integrating with your app
Your frontend can fetch and draw polygons:
- **/risk/areas** → set polygon colors by `risk_score` (e.g., <0.4 green, 0.4–0.75 amber, >0.75 red)
- **/geofences** → draw fences and react to client GPS entry/exit
- Show **pop-ups** with `reason` + `updated_at` (already provided in `properties`)

## 6) Notes
- Models are in `app/models.py`.
- If you alter tables, you can keep using `Base.metadata.create_all` (dev) or wire Alembic later.
- The DB is initialized with PostGIS via `docker/db-init.sql`.
- Default DB URL is set in `backend/.env` (used by SQLAlchemy).

## 7) Next steps (when you have time)
- Add `location_pings`, `alerts`, and simple **anomaly rules**.
- Expose `/alerts` and `/panic`.
- Add auth (JWT) and roles (officer/admin).

— Generated on 2025-09-07 14:56:36
