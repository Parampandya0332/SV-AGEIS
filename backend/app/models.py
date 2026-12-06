"""SQLAlchemy ORM models for VIGIL-AI."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from .database import Base


class Camera(Base):
    __tablename__ = "cameras"

    id = Column(String, primary_key=True, default=lambda: f"CAM-{uuid.uuid4().hex[:6].upper()}")
    name = Column(String, nullable=False)
    location_lat = Column(Float, nullable=True)
    location_lon = Column(Float, nullable=True)
    location_name = Column(String, nullable=True)
    source = Column(String, nullable=False)
    is_active = Column(Boolean, default=False, nullable=False)

    metric_snapshots = relationship("MetricSnapshot", back_populates="camera", cascade="all, delete-orphan")
    threshold_configs = relationship("ThresholdConfig", back_populates="camera", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="camera", cascade="all, delete-orphan")


class MetricSnapshot(Base):
    __tablename__ = "metric_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    camera_id = Column(String, ForeignKey("cameras.id"), nullable=False, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    person_count = Column(Integer, default=0, nullable=False)
    lighting_status = Column(String, nullable=True)
    avg_brightness = Column(Float, nullable=True)
    # Legacy columns retained for compatibility with existing SQLite databases.
    fire_smoke_detected = Column(Boolean, default=False, nullable=False)
    fire_confidence = Column(Float, default=0.0, nullable=True)
    gender_male_est = Column(Integer, default=0, nullable=True)
    gender_female_est = Column(Integer, default=0, nullable=True)
    violence_detected = Column(Boolean, default=False, nullable=False)
    fall_detected = Column(Boolean, default=False, nullable=False)
    harassment_detected = Column(Boolean, default=False, nullable=False)
    harassment_confidence = Column(Float, default=0.0, nullable=True)
    detected_faces = Column(JSON, nullable=True)

    camera = relationship("Camera", back_populates="metric_snapshots")


class ThresholdConfig(Base):
    __tablename__ = "threshold_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    camera_id = Column(String, ForeignKey("cameras.id"), nullable=False, index=True)
    time_bucket = Column(String, nullable=False)
    person_count_warn = Column(Integer, nullable=False, default=15)
    person_count_danger = Column(Integer, nullable=False, default=30)
    brightness_warn = Column(Float, nullable=False, default=80.0)
    # Legacy column retained for existing threshold rows.
    fire_confidence_warn = Column(Float, nullable=False, default=0.65)
    violence_threshold = Column(Float, nullable=False, default=0.82)
    fall_threshold = Column(Float, nullable=False, default=0.6)
    harassment_threshold = Column(Float, nullable=False, default=0.55)

    camera = relationship("Camera", back_populates="threshold_configs")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(String, primary_key=True, default=lambda: f"ALT-{uuid.uuid4().hex[:6].upper()}")
    camera_id = Column(String, ForeignKey("cameras.id"), nullable=False, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    category = Column(String, nullable=False)
    severity = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    recommended_action = Column(Text, nullable=True)
    status = Column(String, default="pending_validation", nullable=False)
    operator_id = Column(String, nullable=True)
    dispatched_service = Column(String, nullable=True)
    validated_at = Column(DateTime, nullable=True)
    elevated_metrics = Column(JSON, nullable=True)
    gemma_confidence = Column(Float, nullable=True)
    gemma_rationale = Column(Text, nullable=True)
    frame_base64 = Column(Text, nullable=True)

    camera = relationship("Camera", back_populates="alerts")
