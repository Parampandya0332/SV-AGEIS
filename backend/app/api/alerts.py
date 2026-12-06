"""Alert management endpoints."""

from fastapi import APIRouter, HTTPException, Query, Request
from typing import List, Optional

from ..schemas import AlertResponse, AlertValidateRequest, AlertDismissRequest, AlertActionRequest


router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.post("/{alert_id}/action", response_model=AlertResponse)
async def perform_alert_action(
    alert_id: str, body: AlertActionRequest, request: Request
) -> dict:
    """Perform a tactical action on an alert (e.g., dispatch services)."""
    alert_manager = _get_alert_manager(request)
    
    # Map high-level actions to system status
    status_map = {
        "resolve": "resolved",
        "dispatch_police": "dispatched",
        "dispatch_ambulance": "dispatched",
        "mute": "acknowledged"
    }
    
    new_status = status_map.get(body.action, "updated")
    
    alert = alert_manager.get_alert(alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
        
    alert["status"] = new_status
    alert["operator_id"] = body.operator_id
    alert["dispatched_service"] = body.action
    if body.notes:
        alert["description"] += f"\n\n[Operator Note]: {body.notes}"
        
    # Persist and broadcast
    alert_manager._update_alert_in_db(alert)
    if alert_manager.websocket_hub:
        await alert_manager.websocket_hub.broadcast({
            "type": "alert_updated",
            "alert": alert
        })
        
    return alert


def _get_alert_manager(request: Request):
    """Retrieve the AlertManager from app.state."""
    manager = getattr(request.app.state, "alert_manager", None)
    if manager is None:
        raise HTTPException(status_code=503, detail="Alert manager not initialized")
    return manager


@router.get("/", response_model=List[AlertResponse])
def list_alerts(
    request: Request,
    severity: Optional[str] = Query(None, description="Filter by severity"),
    status: Optional[str] = Query(None, description="Filter by status"),
    camera_id: Optional[str] = Query(None, description="Filter by camera ID"),
    limit: int = Query(50, ge=1, le=500, description="Max alerts to return"),
) -> List[dict]:
    """List alerts with optional filters."""
    alert_manager = _get_alert_manager(request)
    alerts = alert_manager.get_active_alerts()
    results = list(alerts)

    if severity is not None:
        results = [a for a in results if a.get("severity") == severity]
    if status is not None:
        results = [a for a in results if a.get("status") == status]
    if camera_id is not None:
        results = [a for a in results if a.get("camera_id") == camera_id]

    return results[:limit]


@router.get("/{alert_id}", response_model=AlertResponse)
def get_alert(alert_id: str, request: Request) -> dict:
    """Get a single alert by ID."""
    alert_manager = _get_alert_manager(request)
    alert = alert_manager.get_alert(alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.post("/{alert_id}/validate", response_model=AlertResponse)
async def validate_alert(
    alert_id: str, body: AlertValidateRequest, request: Request
) -> dict:
    """Validate an alert and route to emergency services."""
    alert_manager = _get_alert_manager(request)
    alert = await alert_manager.validate_alert(alert_id, body.operator_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.post("/{alert_id}/dismiss", response_model=AlertResponse)
async def dismiss_alert(
    alert_id: str, body: AlertDismissRequest, request: Request
) -> dict:
    """Dismiss an alert as false positive."""
    alert_manager = _get_alert_manager(request)
    alert = await alert_manager.dismiss_alert(alert_id, body.operator_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.post("/{alert_id}/analyze", response_model=AlertResponse)
async def analyze_alert_with_gemma(alert_id: str, request: Request) -> dict:
    """Trigger manual AI verification for an existing alert using Gemma Vision."""
    import base64
    import cv2
    import numpy as np
    import logging

    logger = logging.getLogger(__name__)
    alert_manager = _get_alert_manager(request)
    event_classifier = getattr(request.app.state, "event_classifier", None)

    # 1. Fetch Alert
    alert = alert_manager.get_alert(alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")

    # 2. Check if frame exists
    frame_b64 = alert.get("frame_base64")
    if not frame_b64:
        raise HTTPException(status_code=400, detail="No snapshot frame available for this alert")

    # 3. Decode frame
    try:
        img_bytes = base64.b64decode(frame_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Failed to decode image from base64")
    except Exception as e:
        logger.error(f"Failed to decode alert frame: {e}")
        raise HTTPException(status_code=400, detail="Corrupted image data in alert")

    # 4. Get metadata for context
    elevated = alert.get("elevated_metrics", {})
    person_count = 0
    if "person_count" in elevated:
        person_count = elevated["person_count"].get("value", 0)

    # 5. Call Gemma via client
    client = event_classifier._get_gemma_client()
    if client is None:
        raise HTTPException(status_code=503, detail="Gemma Vision client not available")

    try:
        # Perform analysis (ignore interval for manual requests)
        result = client.classify_frame(frame, person_count, "Manual Operator Review")
        
        if result is None:
            raise ValueError("Gemma Vision returned an empty result")

        # 6. Update alert state
        alert["gemma_confidence"] = getattr(result, "confidence", 0.0)
        alert["gemma_rationale"] = getattr(result, "rationale", "AI analysis failed to provide a description.")
        
        # Persist update
        alert_manager._update_alert_in_db(alert)
        
        # Broadcast update to all dashboard listeners
        if alert_manager.websocket_hub:
            await alert_manager.websocket_hub.broadcast({
                "type": "alert_updated",
                 "alert": alert
            })
            
        return alert
    except Exception as e:
        logger.error(f"Gemma manual analysis error: {e}")
        raise HTTPException(status_code=500, detail=f"AI analysis failed: {str(e)}")
