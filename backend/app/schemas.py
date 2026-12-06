"""Pydantic schemas for VIGIL-AI API request/response validation."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Camera
# ---------------------------------------------------------------------------

class CameraCreate(BaseModel):
    """Schema for creating a new camera entry."""

    name: str = Field(..., description="Human-readable camera name")
    location_lat: Optional[float] = Field(None, description="Latitude of camera position")
    location_lon: Optional[float] = Field(None, description="Longitude of camera position")
    location_name: Optional[str] = Field(None, description="Descriptive location label")
    source: str = Field(..., description="Video source URL or device path")

    model_config = {"from_attributes": True}


class CameraResponse(BaseModel):
    """Schema for returning a single camera."""

    id: str = Field(..., description="Unique camera identifier")
    name: str
    location_lat: Optional[float] = None
    location_lon: Optional[float] = None
    location_name: Optional[str] = None
    source: str
    is_active: bool

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# MetricSnapshot
# ---------------------------------------------------------------------------

class MetricSnapshotResponse(BaseModel):
    """Schema for a single metric snapshot reading."""

    id: int
    camera_id: str
    timestamp: datetime
    person_count: int = Field(0, description="Detected person count")
    lighting_status: Optional[str] = Field(None, description="Lighting condition label")
    avg_brightness: Optional[float] = Field(None, description="Average frame brightness")
    gender_male_est: Optional[int] = Field(None, description="Estimated male count")
    gender_female_est: Optional[int] = Field(None, description="Estimated female count")
    harassment_detected: bool = Field(False, description="Whether harassment was detected")

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# ThresholdConfig
# ---------------------------------------------------------------------------

class ThresholdConfigResponse(BaseModel):
    """Schema for returning a threshold configuration."""

    id: int
    camera_id: str
    time_bucket: str = Field(..., description="Time bucket this config applies to")
    person_count_warn: int
    person_count_danger: int
    brightness_warn: float
    violence_threshold: float
    fall_threshold: float
    harassment_threshold: float

    model_config = {"from_attributes": True}


class ThresholdConfigUpdate(BaseModel):
    """Schema for updating threshold values on an existing config."""

    time_bucket: Optional[str] = None
    person_count_warn: Optional[int] = None
    person_count_danger: Optional[int] = None
    brightness_warn: Optional[float] = None
    violence_threshold: Optional[float] = None
    fall_threshold: Optional[float] = None
    harassment_threshold: Optional[float] = None


# ---------------------------------------------------------------------------
# Alert
# ---------------------------------------------------------------------------

class AlertResponse(BaseModel):
    """Schema for returning a single alert."""

    id: str
    camera_id: str
    timestamp: datetime
    category: str = Field(..., description="Alert category")
    severity: str = Field(..., description="Alert severity (yellow/orange/red)")
    description: str
    recommended_action: Optional[str] = None
    status: str = Field("pending_validation", description="Current alert status")
    operator_id: Optional[str] = None
    dispatched_service: Optional[str] = None
    validated_at: Optional[datetime] = None
    elevated_metrics: Optional[dict[str, Any]] = None
    gemma_confidence: Optional[float] = None
    gemma_rationale: Optional[str] = None
    frame_base64: Optional[str] = None

    model_config = {"from_attributes": True}


class AlertValidateRequest(BaseModel):
    """Request body to validate (acknowledge) an alert."""

    operator_id: str = Field(..., description="ID of the operator validating the alert")



class AlertDismissRequest(BaseModel):
    """Request body to dismiss a false-positive alert."""

    operator_id: str = Field(..., description="ID of the operator dismissing the alert")


class AlertActionRequest(BaseModel):
    """Request body for operator-driven emergency actions."""

    operator_id: str = Field(..., description="ID of the operator performing the action")
    action: str = Field(..., description="Action type (dispatch_police, dispatch_ambulance, resolve, etc.)")
    notes: Optional[str] = Field(None, description="Optional notes from the operator")


# ---------------------------------------------------------------------------
# Pipeline / event schemas
# ---------------------------------------------------------------------------

class FrameMetricsSchema(BaseModel):
    """Metrics extracted from a single processed frame."""

    person_count: int = Field(0, description="Detected person count")
    lighting_status: Optional[str] = Field(None, description="Lighting condition label")
    avg_brightness: Optional[float] = Field(None, description="Average brightness value")
    gender_male_est: Optional[int] = Field(None, description="Estimated male count")
    gender_female_est: Optional[int] = Field(None, description="Estimated female count")

    model_config = {"from_attributes": True}


class EventPacketSchema(BaseModel):
    """Raw event packet emitted by the detection pipeline."""

    camera_id: str
    timestamp: datetime
    elevated_metrics: dict[str, Any]

    model_config = {"from_attributes": True}


class ClassifiedEventSchema(BaseModel):
    """Event after classification by the event classifier."""

    camera_id: str
    timestamp: datetime
    category: str = Field(..., description="Alert category")
    severity: str = Field(..., description="Alert severity")
    description: str
    recommended_action: Optional[str] = None
    dispatched_service: Optional[str] = None
    elevated_metrics: Optional[dict[str, Any]] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

class DashboardStats(BaseModel):
    """Aggregate statistics for the dashboard overview."""

    total_cameras: int
    active_cameras: int
    active_alerts: int
    pending_validation: int
    alerts_by_category: dict[str, int] = Field(
        default_factory=dict, description="Alert counts keyed by category"
    )
    alerts_by_severity: dict[str, int] = Field(
        default_factory=dict, description="Alert counts keyed by severity"
    )

    model_config = {"from_attributes": True}
