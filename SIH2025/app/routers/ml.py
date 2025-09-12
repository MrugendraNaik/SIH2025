# app/routers/ml.py
from fastapi import APIRouter, Query, Body, HTTPException
from typing import Dict, Any, List, Optional
import os, pickle
import numpy as np
from sklearn.linear_model import SGDClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from app.services.osm_live import fetch_overpass, to_geojson

router = APIRouter(prefix="/ml", tags=["ml"])

MODEL_PATH = os.getenv("RISK_MODEL_PATH", "models/risk_model.pkl")

# ----------------- Features -----------------
TAG_KEYS = [
    # binary indicators derived from tags / level
    "is_restricted", "is_safe",
    "is_military", "is_aerodrome",
    "is_park_or_garden",
    # you can add more engineered features later (area, perimeter, density, etc.)
]

def extract_features(props: Dict[str, Any]) -> np.ndarray:
    level = (props.get("level") or "").upper()
    tags = props.get("tags", {}) or {}

    is_restricted = 1.0 if level == "RESTRICTED" else 0.0
    is_safe      = 1.0 if level == "SAFE" else 0.0
    is_military  = 1.0 if ("military" in tags) or (tags.get("landuse") == "military") else 0.0
    is_aerodrome = 1.0 if tags.get("aeroway") == "aerodrome" else 0.0
    is_park      = 1.0 if tags.get("leisure") in ("park", "garden") else 0.0

    return np.array([is_restricted, is_safe, is_military, is_aerodrome, is_park], dtype=float)

def heuristic_score(props: Dict[str,Any]) -> float:
    score = 0.5
    if (props.get("level") or "").upper() == "RESTRICTED":
        score = 0.85
    elif (props.get("level") or "").upper() == "SAFE":
        score = 0.20
    tags = props.get("tags", {}) or {}
    if "military" in tags or tags.get("landuse") == "military":
        score += 0.10
    if tags.get("aeroway") == "aerodrome":
        score += 0.05
    if tags.get("leisure") in ("park", "garden"):
        score -= 0.15
    return max(0.0, min(1.0, score))

def label_from_score(s: float) -> str:
    if s >= 0.70: return "UNSAFE"
    if s >= 0.40: return "CAUTION"
    return "SAFE"

# ----------------- Model load/save -----------------
def build_default_pipeline() -> Pipeline:
    # Online-capable linear classifier with probability-ish output via decision_function + sigmoid
    clf = SGDClassifier(loss="log_loss", max_iter=1, learning_rate="optimal", random_state=42)
    return Pipeline([("scaler", StandardScaler(with_mean=False)), ("clf", clf)])

def load_model() -> Optional[Pipeline]:
    if os.path.exists(MODEL_PATH):
        try:
            with open(MODEL_PATH, "rb") as f:
                return pickle.load(f)
        except Exception:
            return None
    return None

def save_model(model: Pipeline) -> None:
    os.makedirs(os.path.dirname(MODEL_PATH) or ".", exist_ok=True)
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(model, f)

# Try to keep a singleton in memory to accumulate online learning
_model_mem: Optional[Pipeline] = None

def get_or_create_model() -> Pipeline:
    global _model_mem
    if _model_mem is None:
        m = load_model()
        if m is None:
            m = build_default_pipeline()
            # Important: partial_fit needs classes upfront at least once
            X0 = np.zeros((1, len(TAG_KEYS)), dtype=float)
            y0 = np.array([0], dtype=int)  # 0 = SAFE, 1 = UNSAFE
            m.named_steps["clf"].partial_fit(X0, y0, classes=np.array([0,1], dtype=int))
        _model_mem = m
    return _model_mem

# ----------------- API -----------------

@router.get("/score_osm")
def score_osm_area(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius_m: int = Query(2500, ge=200, le=10000),
):
    """
    Pull OSM polygons near (lat, lon), extract features, predict risk.
    If a trained model exists/has learned, use it; else heuristic fallback.
    """
    restricted = fetch_overpass("restricted", lat, lon, radius_m)
    safe = fetch_overpass("safe", lat, lon, radius_m)
    fc = {"type": "FeatureCollection", "features": []}
    fc["features"].extend(to_geojson(restricted.get("elements", []), "RESTRICTED")["features"])
    fc["features"].extend(to_geojson(safe.get("elements", []), "SAFE")["features"])

    model = get_or_create_model()
    out_feats = []
    use_model = model is not None

    for feat in fc["features"]:
        props = dict(feat.get("properties", {}))
        x = extract_features(props).reshape(1, -1)

        if use_model:
            try:
                # SGD with log_loss supports predict_proba
                if hasattr(model, "predict_proba"):
                    proba = model.predict_proba(x)[0][1]
                else:
                    # decision_function -> pseudo probability
                    df = model.decision_function(x)
                    proba = 1.0 / (1.0 + np.exp(-df))[0]
                s = float(proba)
            except Exception:
                s = heuristic_score(props)
        else:
            s = heuristic_score(props)

        props["risk_score"] = round(s, 3)
        props["level_ml"] = label_from_score(s)
        out_feats.append({"type":"Feature","properties": props, "geometry": feat["geometry"]})

    return {"type":"FeatureCollection","features": out_feats}

@router.post("/fit_online")
def fit_online(
    # Accepts a list of labeled examples to improve the model in-place
    items: List[Dict[str, Any]] = Body(
        ...,
        example=[{
            "properties": {"level":"RESTRICTED","tags":{"landuse":"military"}},
            "label": 1
        }]
    ),
    save: bool = Query(True, description="Persist to disk after update")
):
    """
    Online learning endpoint.
    Request body: [{"properties": {...}, "label": 0|1}, ...]
    label: 0=SAFE, 1=UNSAFE
    """
    if not items:
        raise HTTPException(400, "Empty items")

    X_list, y_list = [], []
    for it in items:
        props = it.get("properties") or {}
        lbl = it.get("label")
        if lbl not in (0,1):
            continue
        X_list.append(extract_features(props))
        y_list.append(int(lbl))

    if not X_list:
        raise HTTPException(400, "No valid labeled items")

    X = np.vstack(X_list)
    y = np.array(y_list, dtype=int)

    model = get_or_create_model()
    # Update the underlying SGD classifier
    clf = model.named_steps["clf"]
    clf.partial_fit(model.named_steps["scaler"].fit_transform(X), y, classes=np.array([0,1], dtype=int))

    # Rewrap the pipeline with fitted scaler + updated clf
    # (We just fitted the scaler on X above; for robustness in production you'd maintain a running scaler)
    model = Pipeline([("scaler", model.named_steps["scaler"]), ("clf", clf)])
    # put back to memory
    global _model_mem
    _model_mem = model
    if save:
        save_model(model)

    return {"updated": int(len(y)), "classes": [0,1]}

@router.post("/autolabel_and_fit")
def autolabel_and_fit(
    lat: float = Query(...),
    lon: float = Query(...),
    radius_m: int = Query(2500),
    save: bool = Query(True)
):
    """
    Self-training bootstrap:
    - Fetch polygons
    - Use heuristic to assign pseudo-labels
    - partial_fit the model
    """
    restricted = fetch_overpass("restricted", lat, lon, radius_m)
    safe = fetch_overpass("safe", lat, lon, radius_m)
    fc = {"type": "FeatureCollection", "features": []}
    fc["features"].extend(to_geojson(restricted.get("elements", []), "RESTRICTED")["features"])
    fc["features"].extend(to_geojson(safe.get("elements", []), "SAFE")["features"])

    X_list, y_list = [], []
    for feat in fc["features"]:
        props = feat.get("properties", {})
        s = heuristic_score(props)
        y = 1 if s >= 0.7 else 0   # UNSAFE if high risk score, else SAFE (very simple)
        X_list.append(extract_features(props))
        y_list.append(y)

    if not X_list:
        return {"updated": 0}

    X = np.vstack(X_list)
    y = np.array(y_list, dtype=int)

    model = get_or_create_model()
    # fit scaler on current batch and update clf
    scaler = model.named_steps["scaler"]
    clf = model.named_steps["clf"]
    Xs = scaler.fit_transform(X)
    clf.partial_fit(Xs, y, classes=np.array([0,1], dtype=int))
    model = Pipeline([("scaler", scaler), ("clf", clf)])

    global _model_mem
    _model_mem = model
    if save:
        save_model(model)

    return {"updated": int(len(y))}
