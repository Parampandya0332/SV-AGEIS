"""Known Faces management and sightings API router."""

from __future__ import annotations

import re
import shutil
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..core.face_recognizer import SUPPORTED_EXTENSIONS, _format_person_name

router = APIRouter(prefix="/api/faces", tags=["faces"])


def _get_face_recognizer(request: Request):
    vp = getattr(request.app.state, "video_processor", None)
    if vp is None or getattr(vp, "face_recognizer", None) is None:
        raise HTTPException(status_code=503, detail="Face recognizer not initialized")
    return vp.face_recognizer


class FaceThresholdUpdate(BaseModel):
    match_threshold: float = Field(..., ge=0.20, le=0.85)


@router.get("/")
def list_known_faces(request: Request) -> dict[str, Any]:
    """Return registered known persons from the watched folder plus recent sightings."""
    recognizer = _get_face_recognizer(request)
    summary = recognizer.get_summary()
    camera_manager = getattr(request.app.state, "camera_manager", None)
    summary["sightings"] = (
        camera_manager.get_face_sightings(limit=30) if camera_manager else []
    )
    return summary


@router.get("/sightings")
def get_face_sightings(
    request: Request,
    camera_id: Optional[str] = Query(None),
    limit: int = Query(30, ge=1, le=100),
) -> list[dict[str, Any]]:
    """Return recent recognized face sightings."""
    camera_manager = getattr(request.app.state, "camera_manager", None)
    if camera_manager is None:
        return []
    return camera_manager.get_face_sightings(camera_id=camera_id, limit=limit)


@router.post("/reload")
def reload_known_faces(request: Request) -> dict[str, Any]:
    """Force rescan of the known_faces folder."""
    recognizer = _get_face_recognizer(request)
    return recognizer.reload(force=True)


@router.put("/threshold")
def update_face_threshold(body: FaceThresholdUpdate, request: Request) -> dict[str, Any]:
    """Update the cosine-similarity threshold for face recognition."""
    recognizer = _get_face_recognizer(request)
    new_val = recognizer.set_match_threshold(body.match_threshold)
    return {"match_threshold": new_val}


@router.post("/upload")
async def upload_known_face(
    request: Request,
    name: str = Form(..., description="Person name (e.g. ved, param)"),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    """Upload a person's photo into the known_faces folder and reload embeddings."""
    recognizer = _get_face_recognizer(request)
    clean_name = re.sub(r"[^a-zA-Z0-9_\- ]", "", name).strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Valid person name is required")

    ext = Path(file.filename or "photo.jpg").suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image format '{ext}'. Use jpg, jpeg, png, bmp, or webp.",
        )

    slug = re.sub(r"\s+", "_", clean_name.lower())
    faces_dir = recognizer.known_faces_dir

    # If a flat file <slug>.<ext> already exists or folder <slug>/ exists,
    # store multiple photos under <slug>/ subfolder so none get overwritten.
    existing_flat = [
        p for p in faces_dir.glob(f"{slug}.*")
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    ]
    person_subdir = faces_dir / slug

    if person_subdir.is_dir() or existing_flat:
        person_subdir.mkdir(parents=True, exist_ok=True)
        for p in existing_flat:
            target_existing = person_subdir / p.name
            if not target_existing.exists():
                shutil.move(str(p), str(target_existing))
        dest = person_subdir / f"{slug}_{uuid.uuid4().hex[:6]}{ext}"
    else:
        dest = faces_dir / f"{slug}{ext}"

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    dest.write_bytes(content)

    summary = recognizer.reload(force=True)
    rel_str = str(dest.relative_to(faces_dir)).replace("\\", "/")
    if rel_str in summary.get("failed_files", {}):
        # Remove unusable image so folder stays clean
        dest.unlink(missing_ok=True)
        recognizer.reload(force=True)
        raise HTTPException(
            status_code=400,
            detail=f"No clear face detected in '{file.filename}'. Please upload a front-facing photo.",
        )

    return {
        "message": f"Registered face for {_format_person_name(clean_name)}",
        "file": rel_str,
        "summary": summary,
    }


@router.get("/photo/{file_path:path}")
def get_face_photo(file_path: str, request: Request):
    """Serve a registered face image from known_faces safely."""
    recognizer = _get_face_recognizer(request)
    base = recognizer.known_faces_dir.resolve()
    target = (base / file_path).resolve()
    if not str(target).startswith(str(base)) or not target.is_file():
        raise HTTPException(status_code=404, detail="Photo not found")
    return FileResponse(target)


@router.delete("/{person_name}")
def delete_known_person(person_name: str, request: Request) -> dict[str, Any]:
    """Delete all photos registered for *person_name* from known_faces."""
    recognizer = _get_face_recognizer(request)
    faces_dir = recognizer.known_faces_dir
    target_formatted = _format_person_name(person_name)
    removed = 0

    # Remove matching subfolder(s)
    for sub in list(faces_dir.iterdir()):
        if sub.is_dir() and _format_person_name(sub.name) == target_formatted:
            shutil.rmtree(sub, ignore_errors=True)
            removed += 1

    # Remove matching flat files
    for p in list(faces_dir.iterdir()):
        if (
            p.is_file()
            and p.suffix.lower() in SUPPORTED_EXTENSIONS
            and _format_person_name(p.stem) == target_formatted
        ):
            p.unlink(missing_ok=True)
            removed += 1

    if removed == 0:
        raise HTTPException(status_code=404, detail=f"Person '{person_name}' not found")

    summary = recognizer.reload(force=True)
    return {"deleted": target_formatted, "summary": summary}
