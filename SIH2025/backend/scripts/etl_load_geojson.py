import sys, os
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
import json, os, sys
import datetime
import psycopg2

DB_URL = os.getenv("RAW_DATABASE_URL", "host=db dbname=sih user=postgres password=postgres port=5432")

def load_geojson(conn, path, table, mapping, add_updated_at=True):
    import json, datetime
    with open(path, "r", encoding="utf-8") as f:
        gj = json.load(f)

    cur = conn.cursor()
    cur.execute(f"TRUNCATE TABLE {table} RESTART IDENTITY;")

    inserted = 0
    for feat in gj.get("features", []):
        props = (feat.get("properties") or {})
        geom_json = json.dumps(feat.get("geometry"))

        cols, vals = [], []
        for k, col in mapping.items():
            if k == "__geom__":
                continue
            cols.append(col)
            vals.append(props.get(k))

        # Conditionally include updated_at (for tables that have it, e.g., risk_polygons)
        if add_updated_at:
            cols.append("updated_at")
            vals.append(props.get("updated_at"))  # may be None

        col_list = ",".join(cols) + ", geom"
        # placeholders for all non-geom columns except updated_at
        normal_count = len(vals) - (1 if add_updated_at else 0)
        ph_list = ",".join(["%s"] * normal_count)

        if add_updated_at:
            ph_list = (ph_list + "," if ph_list else "") + "COALESCE(%s::timestamptz, NOW())"

        ph_list = (ph_list + "," if ph_list else "") + "ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)"

        sql = f"INSERT INTO {table} ({col_list}) VALUES ({ph_list});"
        cur.execute(sql, vals + [geom_json])
        inserted += 1

    conn.commit()
    cur.close()
    return inserted



def main():
    risk_path = os.getenv("RISK_GEOJSON", "/app/data/seed/risk_polygons.geojson")
    gf_path   = os.getenv("GEOFENCE_GEOJSON", "/app/data/seed/geofences.geojson")
    conn = psycopg2.connect(DB_URL)

    # Ensure tables exist
    from app.models import Base
    from sqlalchemy import create_engine
    engine = create_engine(os.getenv("DATABASE_URL", "postgresql+psycopg2://postgres:postgres@db:5432/sih"))
    Base.metadata.create_all(bind=engine)

    # Load risk polygons
    risk_map = {
    "name": "name",
    "source": "source",
    "risk_score": "risk_score",
    "reason": "reason",
    # updated_at handled in function (auto NOW() if missing)
}

    inserted_risk = load_geojson(conn, risk_path, "risk_polygons", risk_map, add_updated_at=True)
    print(f"Inserted {inserted_risk} risk polygons.")

    # Load geofences
    gf_map = {
        "label":"label",
        "level":"level",
        "active":"active",
    }
    inserted_gf = load_geojson(conn, gf_path, "geofences", gf_map, add_updated_at=False)
    print(f"Inserted {inserted_gf} geofences.")

    conn.close()

if __name__ == "__main__":
    main()
