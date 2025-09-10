
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Enum, Text, ForeignKey, JSON
from geoalchemy2 import Geometry
import enum
from datetime import datetime

Base = declarative_base()

class RiskSource(str, enum.Enum):
    NCRB = "NCRB"
    MoRTH = "MoRTH"
    HAZARD = "HAZARD"
    CITY_AUDIT = "CITY_AUDIT"
    CUSTOM = "CUSTOM"

class RiskPolygon(Base):
    __tablename__ = "risk_polygons"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    source = Column(Enum(RiskSource), nullable=False, default=RiskSource.CUSTOM)
    risk_score = Column(Float, nullable=False)
    reason = Column(Text, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    # Use generic GEOMETRY to accept POLYGON or MULTIPOLYGON
    geom = Column(Geometry(geometry_type='GEOMETRY', srid=4326), nullable=False)

class GeoFenceLevel(str, enum.Enum):
    SAFE = "SAFE"
    CAUTION = "CAUTION"
    UNSAFE = "UNSAFE"

class GeoFence(Base):
    __tablename__ = "geofences"
    id = Column(Integer, primary_key=True, autoincrement=True)
    label = Column(String(255), nullable=False)
    level = Column(Enum(GeoFenceLevel), nullable=False, default=GeoFenceLevel.SAFE)
    active = Column(Boolean, nullable=False, default=True)
    geom = Column(Geometry(geometry_type='GEOMETRY', srid=4326), nullable=False)

class AlertKind(str, enum.Enum):
    PANIC = "PANIC"
    GEOFENCE = "GEOFENCE"
    ANOMALY = "ANOMALY"


class AlertStatus(str, enum.Enum):
    OPEN = "OPEN"
    ACK = "ACK"
    RESOLVED = "RESOLVED"


class PoliceUnit(Base):
    __tablename__ = "police_units"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    geom = Column(Geometry(geometry_type='POINT', srid=4326), nullable=False)


class LocationPing(Base):
    __tablename__ = "location_pings"
    id = Column(Integer, primary_key=True, autoincrement=True)
    trip_id = Column(Integer, nullable=True)
    ts = Column(DateTime, nullable=False, default=datetime.utcnow)
    speed = Column(Float, nullable=True)
    elevation = Column(Float, nullable=True)
    geom = Column(Geometry(geometry_type='POINT', srid=4326), nullable=False)


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(Enum(AlertKind), nullable=False)
    status = Column(Enum(AlertStatus), nullable=False, default=AlertStatus.OPEN)
    trip_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    details = Column(JSON, nullable=True)   # <-- renamed from `metadata`
    geom = Column(Geometry(geometry_type='POINT', srid=4326), nullable=False)
