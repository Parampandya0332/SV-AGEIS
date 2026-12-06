"""Threshold configuration endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import List

from ..database import get_db
from ..models import ThresholdConfig
from ..schemas import ThresholdConfigUpdate, ThresholdConfigResponse

router = APIRouter(prefix="/api/thresholds", tags=["thresholds"])


def _get_threshold_engine(request: Request):
    """Retrieve the ThresholdEngine from app.state."""
    engine = getattr(request.app.state, "threshold_engine", None)
    if engine is None:
        raise HTTPException(
            status_code=503, detail="Threshold engine not initialized"
        )
    return engine


@router.get("/", response_model=List[ThresholdConfigResponse])
def list_thresholds(
    request: Request, db: Session = Depends(get_db)
) -> List[dict]:
    """List threshold configurations for all cameras.
    
    Returns one effective config per camera — either the persisted override
    or a virtualised set derived from the live threshold engine.
    """
    from ..models import Camera
    cameras = db.query(Camera).all()
    
    # Index persisted configs by camera_id — take one row per camera 
    # (cameras can have multiple time_bucket rows; we show the first)
    persisted: dict[str, any] = {}
    for c in db.query(ThresholdConfig).all():
        if c.camera_id not in persisted:
            persisted[c.camera_id] = c
    
    engine = _get_threshold_engine(request)
    results = []
    
    for cam in cameras:
        if cam.id in persisted:
            results.append(persisted[cam.id])
        else:
            # Derive virtual config from the engine at noon (afternoon bucket)
            t_set = engine.get_thresholds(cam.id)
            results.append({
                "id": -1,
                "camera_id": cam.id,
                "time_bucket": t_set.time_bucket,
                "person_count_warn": t_set.person_count_warn,
                "person_count_danger": t_set.person_count_danger,
                "brightness_warn": t_set.brightness_warn,
                "violence_threshold": t_set.violence_threshold,
                "fall_threshold": t_set.fall_threshold,
                "harassment_threshold": t_set.harassment_threshold,
            })
            
    return results



@router.get("/{camera_id}", response_model=ThresholdConfigResponse)
def get_threshold(camera_id: str, db: Session = Depends(get_db)) -> ThresholdConfig:
    """Get threshold configuration for a camera."""
    config = (
        db.query(ThresholdConfig)
        .filter(ThresholdConfig.camera_id == camera_id)
        .first()
    )
    if config is None:
        raise HTTPException(status_code=404, detail="Threshold config not found")
    return config


@router.put("/{camera_id}", response_model=ThresholdConfigResponse)
def update_threshold(
    camera_id: str,
    config_in: ThresholdConfigUpdate,
    request: Request,
    db: Session = Depends(get_db),
) -> ThresholdConfig:
    """Update threshold configuration for a camera."""
    configs = (
        db.query(ThresholdConfig)
        .filter(ThresholdConfig.camera_id == camera_id)
        .all()
    )
    if not configs:
        # Seed defaults from current threshold engine so omitted fields aren't reset
        engine = _get_threshold_engine(request)
        current = engine.get_thresholds(camera_id)
        bucket = config_in.time_bucket or current.time_bucket
        config = ThresholdConfig(
            camera_id=camera_id,
            time_bucket=bucket,
            person_count_warn=current.person_count_warn,
            person_count_danger=current.person_count_danger,
            brightness_warn=current.brightness_warn,
            violence_threshold=current.violence_threshold,
            fall_threshold=current.fall_threshold,
            harassment_threshold=current.harassment_threshold,
        )
        db.add(config)
        configs = [config]

    update_data = config_in.model_dump(exclude_unset=True)
    for cfg in configs:
        for field, value in update_data.items():
            setattr(cfg, field, value)

    db.commit()
    db.refresh(configs[0])

    # Refresh the threshold engine cache so live processing picks up changes
    threshold_engine = _get_threshold_engine(request)
    threshold_engine.refresh_cache(camera_id)

    return configs[0]
