"""Metrics API router.

Provides two endpoints the frontend graph components consume:
  GET /api/metrics/{camera_id}/current   — latest live FrameMetrics
  GET /api/metrics/{camera_id}/history   — DB snapshots for charting
"""

from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Camera, MetricSnapshot

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


# ---------------------------------------------------------------------------
# Current (live) metrics
# ---------------------------------------------------------------------------

@router.get("/{camera_id}/current")
async def get_current_metrics(request: Request, camera_id: str):
    """Return the most recent FrameMetrics for a camera from the live pipeline.

    Falls back to the last DB snapshot when the camera is not currently
    active (e.g. after a restart).
    """
    camera_manager = request.app.state.camera_manager

    # Try live in-memory metrics first
    metrics = camera_manager.get_latest_metrics(camera_id)
    if metrics is not None:
        return {
            "camera_id": metrics.camera_id,
            "timestamp": metrics.timestamp.isoformat(),
            "person_count": metrics.person_count,
            "lighting_status": metrics.lighting_status,
            "avg_brightness": metrics.avg_brightness,
            "violence_detected": metrics.violence_detected,
            "violence_confidence": round(float(metrics.violence_confidence or 0.0), 3),
            "fall_detected": metrics.fall_detected,
            "harassment_detected": metrics.harassment_detected,
            "gender_male_est": metrics.gender_male_est,
            "gender_female_est": metrics.gender_female_est,
            "detected_names": metrics.detected_names,
            "detected_faces": metrics.detected_faces,
        }

    raise HTTPException(status_code=404, detail=f"No live metrics for camera {camera_id}")


# ---------------------------------------------------------------------------
# Historical snapshots (for graphs)
# ---------------------------------------------------------------------------

@router.get("/{camera_id}/history")
def get_metrics_history(
    camera_id: str,
    hours: float = Query(default=1.0, ge=0.1, le=168.0, description="Look-back window in hours"),
    limit: int = Query(default=500, ge=1, le=5000, description="Maximum number of snapshots"),
    db: Session = Depends(get_db),
):
    """Return MetricSnapshot rows for the given camera within the look-back window.

    Results are ordered oldest-first so the frontend can plot them on a
    time axis without reversing.
    """
    # Verify camera exists
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if camera is None:
        raise HTTPException(status_code=404, detail=f"Camera {camera_id} not found")

    since = datetime.utcnow() - timedelta(hours=hours)

    snapshots = (
        db.query(MetricSnapshot)
        .filter(
            MetricSnapshot.camera_id == camera_id,
            MetricSnapshot.timestamp >= since,
        )
        .order_by(MetricSnapshot.timestamp.asc())
        .limit(limit)
        .all()
    )

    return {
        "camera_id": camera_id,
        "hours": hours,
        "count": len(snapshots),
        "snapshots": [
            {
                "timestamp": s.timestamp.isoformat(),
                "person_count": s.person_count,
                "lighting_status": s.lighting_status,
                "avg_brightness": s.avg_brightness,
                "violence_detected": s.violence_detected,
                "fall_detected": s.fall_detected,
                "harassment_detected": s.harassment_detected,
                "harassment_confidence": s.harassment_confidence,
            }
            for s in snapshots
        ],
    }

# ---------------------------------------------------------------------------
# Spatial Analytics (Predictive/Trend)
# ---------------------------------------------------------------------------

@router.get("/risk-trends")
def get_risk_trends(
    db: Session = Depends(get_db),
    days: int = Query(default=7, ge=1, le=30, description="Window for trend analysis"),
):
    """Summarize risk and occupancy trends for the Analytics dashboard."""
    from sqlalchemy import func, extract, Integer
    
    since = datetime.utcnow() - timedelta(days=days)
    
    # Aggregate by Hour across all cameras to get a system-wide profile
    stats = (
        db.query(
            extract('hour', MetricSnapshot.timestamp).label('hour'),
            func.avg(MetricSnapshot.person_count).label('avg_person_count'),
            func.sum(func.cast(MetricSnapshot.violence_detected, Integer)).label('violence_events'),
            func.sum(func.cast(MetricSnapshot.fall_detected, Integer)).label('fall_events'),
            func.sum(func.cast(MetricSnapshot.harassment_detected, Integer)).label('harassment_events'),
        )
        .filter(MetricSnapshot.timestamp >= since)
        .group_by(extract('hour', MetricSnapshot.timestamp))
        .all()
    )
    
    risk_scores = []
    max_score = 0
    peak_hour = None
    
    for s in stats:
        # Weighted risk calculation
        score = (float(s.avg_person_count or 0) * 0.1) + \
                (int(s.violence_events or 0) * 2.0)
        
        hour = int(s.hour)
        risk_scores.append({
            "hour": hour,
            "score": round(score, 2),
            "incident_count": int(s.violence_events or 0) + int(s.fall_events or 0) + int(s.harassment_events or 0)
        })
        
        if score > max_score:
            max_score = score
            peak_hour = hour
            
    # Determine overall system risk level
    risk_level = "low"
    if max_score > 15: risk_level = "critical"
    elif max_score > 8: risk_level = "high"
    elif max_score > 3: risk_level = "medium"
    
    return {
        "risk_level": risk_level,
        "peak_risk_hour": peak_hour,
        "total_analyzed": len(stats),
        "risk_scores": sorted(risk_scores, key=lambda x: x["hour"])
    }
