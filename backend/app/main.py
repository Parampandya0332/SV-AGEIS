"""SV-AGEIS — Automated Alert Generation System from Camera Feeds.

FastAPI application that wires together the video processing pipeline,
event detection, classification, alert management, and real-time
WebSocket dashboard.
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.core.video_processor import VideoStreamProcessor
from app.database import SessionLocal, init_db
from app.models import Camera, MetricSnapshot
from app.pipeline.alert_manager import AlertManager
from app.pipeline.event_classifier import EventClassifier
from app.pipeline.event_detector import EventDetector
from app.pipeline.threshold_engine import ThresholdEngine
from app.api.dashboard import WebSocketHub, hub as ws_hub
from app.services.camera_manager import CameraManager

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize pipeline components on startup, clean up on shutdown."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger.info("Initializing %s pipeline...", settings.APP_NAME)

    # Database
    init_db()

    # Pipeline components
    video_processor = VideoStreamProcessor(model_path=settings.MODEL_PATH)
    threshold_engine = ThresholdEngine(db_session_factory=SessionLocal)
    event_detector = EventDetector(threshold_engine=threshold_engine)
    event_classifier = EventClassifier()
    alert_manager = AlertManager(
        websocket_hub=ws_hub,
        db_session_factory=SessionLocal,
    )
    camera_manager = CameraManager(
        video_processor=video_processor,
        threshold_engine=threshold_engine,
        event_detector=event_detector,
        event_classifier=event_classifier,
        alert_manager=alert_manager,
        websocket_hub=ws_hub,
        db_session_factory=SessionLocal,
    )

    # Store on app.state for route access
    app.state.video_processor = video_processor
    app.state.threshold_engine = threshold_engine
    app.state.event_detector = event_detector
    app.state.event_classifier = event_classifier
    app.state.alert_manager = alert_manager
    app.state.camera_manager = camera_manager

    # Reset stale active flags from previous runs, then auto-register PC camera
    db = SessionLocal()
    cam_id = None
    try:
        db.query(Camera).update({Camera.is_active: False})
        db.commit()

        existing = db.query(Camera).filter(Camera.source == "0").first()
        if existing is None:
            pc_cam = Camera(
                name="PC Camera",
                source="0",
                location_name="Local",
                is_active=False,
            )
            db.add(pc_cam)
            db.commit()
            db.refresh(pc_cam)
            logger.info("Registered PC Camera: %s", pc_cam.id)
            cam_id = pc_cam.id
        else:
            cam_id = existing.id
    except Exception as e:
        logger.error(f"Failed to register PC camera: {e}")
    finally:
        db.close()

    # Only auto-start if explicitly configured
    if cam_id and settings.AUTO_START_PC_CAMERA:
        try:
            started = await camera_manager.start_camera(cam_id, source=0)
            if started:
                db2 = SessionLocal()
                try:
                    cam = db2.query(Camera).filter(Camera.id == cam_id).first()
                    if cam:
                        cam.is_active = True
                        db2.commit()
                finally:
                    db2.close()
                logger.info("PC Camera auto-started successfully")
            else:
                logger.warning("PC Camera auto-start failed")
        except Exception:
            logger.exception("Failed to auto-start PC camera")

    logger.info("%s pipeline initialized. Ready to process feeds.", settings.APP_NAME)
    yield

    # Shutdown
    logger.info("Shutting down %s...", settings.APP_NAME)
    await camera_manager.stop_all()
    logger.info("All cameras stopped. Goodbye.")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title=settings.APP_NAME,
    description="Automated Alert Generation System Utilizing Camera Feeds",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173", # Vite default
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# API routers
# ---------------------------------------------------------------------------

from app.api.cameras import router as cameras_router
from app.api.alerts import router as alerts_router
from app.api.thresholds import router as thresholds_router
from app.api.metrics import router as metrics_router
from app.api.faces import router as faces_router

app.include_router(cameras_router)
app.include_router(alerts_router)
app.include_router(thresholds_router)
app.include_router(metrics_router)
app.include_router(faces_router)


# ---------------------------------------------------------------------------
# Additional API endpoints
# ---------------------------------------------------------------------------

@app.get("/api/stats")
def get_stats():
    """Dashboard statistics."""
    db = SessionLocal()
    try:
        total_cameras = db.query(Camera).count()
        active_cameras = db.query(Camera).filter(Camera.is_active == True).count()
        alert_manager = app.state.alert_manager
        all_alerts = alert_manager.get_active_alerts()
        pending = len([a for a in all_alerts if a.get("status") == "pending_validation"])

        alerts_by_severity = {}
        alerts_by_category = {}
        for a in all_alerts:
            sev = a.get("severity", "unknown")
            cat = a.get("category", "unknown")
            alerts_by_severity[sev] = alerts_by_severity.get(sev, 0) + 1
            alerts_by_category[cat] = alerts_by_category.get(cat, 0) + 1

        return {
            "total_cameras": total_cameras,
            "active_cameras": active_cameras,
            "active_alerts": len(all_alerts),
            "pending_validation": pending,
            "alerts_by_severity": alerts_by_severity,
            "alerts_by_category": alerts_by_category,
        }
    finally:
        db.close()


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws/dashboard")
async def websocket_dashboard(websocket: WebSocket):
    await ws_hub.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            try:
                import json
                msg = json.loads(data)
                if msg.get("type") == "set_quality":
                    camera_id = msg.get("camera_id")
                    quality = msg.get("quality")
                    if camera_id and quality:
                        camera_manager: CameraManager = app.state.camera_manager
                        camera_manager.update_stream_quality(camera_id, quality)
            except Exception:
                # Silently ignore malformed or non-JSON messages
                pass
    except WebSocketDisconnect:
        ws_hub.disconnect(websocket)


@app.get("/")
def root():
    return {
        "app": settings.APP_NAME,
        "version": "1.0.0",
        "docs": "/docs",
    }
