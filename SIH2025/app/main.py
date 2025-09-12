# app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse
from app.routers import osm, ml

app = FastAPI(title="Smart Tourist Safety — Assam (OSM + ML)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # dev-friendly
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok"}

# Routers
app.include_router(osm.router)
app.include_router(ml.router)

# Serve the Leaflet front-end
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def root():
    # Default to Assam map
    return FileResponse("static/map.html")
