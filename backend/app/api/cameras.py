"""Camera CRUD, video upload, and start/stop control endpoints."""

import logging
import re
import uuid
from pathlib import Path
from typing import List, Optional

import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Camera
from ..schemas import CameraCreate, CameraResponse
from .dashboard import hub

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cameras", tags=["cameras"])

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}


def _get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent.parent


def _get_uploaded_videos_dir() -> Path:
    d = _get_project_root() / settings.UPLOADED_VIDEOS_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def _get_camera_manager(request: Request):
    """Retrieve the CameraManager from app.state."""
    manager = getattr(request.app.state, "camera_manager", None)
    if manager is None:
        raise HTTPException(status_code=503, detail="Camera manager not initialized")
    return manager


@router.get("/", response_model=List[CameraResponse])
def list_cameras(db: Session = Depends(get_db)) -> List[Camera]:
    """List all cameras."""
    return db.query(Camera).all()


@router.post("/", response_model=CameraResponse, status_code=201)
def add_camera(camera_in: CameraCreate, db: Session = Depends(get_db)) -> Camera:
    """Add a new camera source."""
    camera = Camera(
        name=camera_in.name,
        source=camera_in.source,
        location_lat=camera_in.location_lat,
        location_lon=camera_in.location_lon,
        location_name=camera_in.location_name,
        is_active=False,
    )
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return camera


@router.get("/available-videos")
def list_available_videos() -> List[dict]:
    """List video files available in uploaded_videos and Test_Videos folders."""
    root = _get_project_root()
    candidates: List[dict] = []
    folders = [
        ("Uploaded", _get_uploaded_videos_dir()),
        ("Test Videos", root.parent / "Test_Videos"),
        ("Test Videos", root / "Test_Videos"),
    ]
    seen: set[str] = set()
    for label, folder in folders:
        if not folder.exists():
            continue
        for p in sorted(folder.iterdir()):
            if p.is_file() and p.suffix.lower() in ALLOWED_VIDEO_EXTENSIONS:
                resolved = str(p.resolve())
                if resolved in seen:
                    continue
                seen.add(resolved)
                candidates.append(
                    {
                        "name": p.stem,
                        "filename": p.name,
                        "source": resolved,
                        "folder": label,
                        "size_mb": round(p.stat().st_size / (1024 * 1024), 2),
                    }
                )
    return candidates


@router.post("/upload-video", response_model=CameraResponse, status_code=201)
async def upload_video_camera(
    request: Request,
    name: str = Form(..., description="Display name for this CCTV video feed"),
    location_name: Optional[str] = Form(None),
    auto_start: bool = Form(True),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> Camera:
    """Upload a CCTV video file and register it as a camera source."""
    ext = Path(file.filename or "video.mp4").suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}",
        )

    safe_stem = re.sub(r"[^a-zA-Z0-9_\-]", "_", Path(file.filename or "cctv").stem)[:50]
    dest_dir = _get_uploaded_videos_dir()
    dest = dest_dir / f"{uuid.uuid4().hex[:8]}_{safe_stem}{ext}"

    try:
        with dest.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
    except Exception as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to save video: {exc}")

    # Verify OpenCV can open the uploaded file
    cap = cv2.VideoCapture(str(dest))
    ok = cap.isOpened()
    cap.release()
    if not ok:
        dest.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail="Uploaded file could not be opened as a valid video stream.",
        )

    camera = Camera(
        name=name.strip() or safe_stem,
        source=str(dest.resolve()),
        location_name=location_name.strip() if location_name else "CCTV Recording",
        is_active=False,
    )
    db.add(camera)
    db.commit()
    db.refresh(camera)

    if auto_start:
        camera_manager = _get_camera_manager(request)
        started = await camera_manager.start_camera(camera.id, camera.source)
        if started:
            camera.is_active = True
            db.commit()
            db.refresh(camera)
            await hub.broadcast(
                {
                    "type": "camera_status_update",
                    "camera_id": camera.id,
                    "is_active": True,
                }
            )

    return camera


@router.get("/{camera_id}", response_model=CameraResponse)
def get_camera(camera_id: str, db: Session = Depends(get_db)) -> Camera:
    """Get a single camera by ID."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    return camera


@router.post("/{camera_id}/start", response_model=CameraResponse)
async def start_camera(
    camera_id: str, request: Request, db: Session = Depends(get_db)
) -> Camera:
    """Start processing for a camera."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")

    camera_manager = _get_camera_manager(request)
    started = await camera_manager.start_camera(camera_id, camera.source)
    if not started:
        raise HTTPException(
            status_code=503,
            detail=f"Failed to start camera stream (source: {camera.source}). "
                   "Check that the webcam is connected and not in use by another app.",
        )
    camera.is_active = True
    db.commit()
    db.refresh(camera)
    
    # Broadcast status change to all UI clients
    await hub.broadcast({
        "type": "camera_status_update",
        "camera_id": camera_id,
        "is_active": True
    })
    
    return camera


@router.post("/{camera_id}/stop", response_model=CameraResponse)
async def stop_camera(
    camera_id: str, request: Request, db: Session = Depends(get_db)
) -> Camera:
    """Stop processing for a camera."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")

    camera_manager = _get_camera_manager(request)
    await camera_manager.stop_camera(camera_id)
    camera.is_active = False
    db.commit()
    db.refresh(camera)
    
    # Broadcast status change to all UI clients
    await hub.broadcast({
        "type": "camera_status_update",
        "camera_id": camera_id,
        "is_active": False
    })
    
    return camera


@router.delete("/{camera_id}", status_code=204)
async def delete_camera(
    camera_id: str, request: Request, db: Session = Depends(get_db)
) -> None:
    """Delete a camera. Stops processing and cleans up related records first."""
    camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")

    source_path = camera.source

    # Always stop stream if active in memory (even if DB flag is out of sync)
    camera_manager = getattr(request.app.state, "camera_manager", None)
    if camera_manager is not None:
        if camera.is_active or camera_id in getattr(camera_manager, "active_streams", {}):
            await camera_manager.stop_camera(camera_id)
        if hasattr(camera_manager, "cleanup_camera"):
            camera_manager.cleanup_camera(camera_id)

    # Clean up downstream pipeline state
    alert_manager = getattr(request.app.state, "alert_manager", None)
    if alert_manager is not None and hasattr(alert_manager, "cleanup_camera"):
        alert_manager.cleanup_camera(camera_id)

    event_detector = getattr(request.app.state, "event_detector", None)
    if event_detector is not None and hasattr(event_detector, "cleanup_camera"):
        event_detector.cleanup_camera(camera_id)

    vp = getattr(request.app.state, "video_processor", None)
    if vp is not None and hasattr(vp, "action_violence_detector"):
        vp.action_violence_detector.cleanup_camera(camera_id)

    threshold_engine = getattr(request.app.state, "threshold_engine", None)
    if threshold_engine is not None:
        threshold_engine.refresh_cache(camera_id)

    db.delete(camera)
    db.commit()

    # Delete uploaded video file if no other camera references it
    try:
        uploaded_dir = _get_uploaded_videos_dir().resolve()
        src = Path(source_path).resolve() if source_path else None
        if src and str(src).startswith(str(uploaded_dir)) and src.is_file():
            still_used = db.query(Camera).filter(Camera.source == source_path).first()
            if still_used is None:
                src.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("Could not clean up uploaded video for %s: %s", camera_id, exc)

    # Broadcast deletion to all UI clients
    await hub.broadcast({
        "type": "camera_status_update",
        "camera_id": camera_id,
        "is_active": False,
        "deleted": True,
    })
