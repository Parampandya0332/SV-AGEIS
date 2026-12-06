"""Dynamic threshold engine.

Computes per-camera, per-time-bucket thresholds from historical
MetricSnapshot data.  Thresholds are cached and recomputed on demand
or when explicitly refreshed.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import numpy as np
from sqlalchemy.orm import Session

from app.config import settings
from app.models import MetricSnapshot, ThresholdConfig

logger = logging.getLogger(__name__)


@dataclass
class ThresholdSet:
    """Resolved thresholds for a (camera, time_bucket) pair."""

    camera_id: str
    time_bucket: str
    person_count_warn: int
    person_count_danger: int
    brightness_warn: float
    violence_threshold: float
    fall_threshold: float
    harassment_threshold: float


class ThresholdEngine:
    """Evaluate FrameMetrics against dynamically computed thresholds.

    Thresholds are derived from the database when possible (percentile-
    based) and fall back to defaults from :pyclass:`Settings` when
    there is insufficient history.
    """

    def __init__(self, db_session_factory) -> None:
        self._session_factory = db_session_factory
        self._cache: dict[tuple[str, str], ThresholdSet] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_thresholds(
        self, camera_id: str, hour: Optional[int] = None
    ) -> ThresholdSet:
        """Return thresholds for *camera_id* at the given hour.

        If *hour* is ``None`` the current hour is used.  Results are
        cached per (camera_id, time_bucket).
        """
        if hour is None:
            hour = datetime.utcnow().hour
        bucket = self._hour_to_bucket(hour)
        key = (camera_id, bucket)

        if key not in self._cache:
            self._cache[key] = self._compute_from_history(camera_id, bucket)

        return self._cache[key]

    def refresh_cache(self, camera_id: Optional[str] = None) -> None:
        """Invalidate cache entries.

        If *camera_id* is provided only that camera's entries are
        dropped; otherwise the entire cache is cleared.
        """
        if camera_id is None:
            self._cache.clear()
        else:
            keys_to_drop = [k for k in self._cache if k[0] == camera_id]
            for k in keys_to_drop:
                del self._cache[k]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _hour_to_bucket(hour: int) -> str:
        if 6 <= hour < 12:
            return "morning"
        if 12 <= hour < 17:
            return "afternoon"
        if 17 <= hour < 21:
            return "evening"
        return "night"

    def _compute_from_history(
        self, camera_id: str, bucket: str
    ) -> ThresholdSet:
        """Compute percentile-based thresholds from the database.

        If the DB has >= 20 historical records for this (camera, bucket),
        the 90th percentile becomes the *warn* threshold and the 95th
        percentile becomes the *danger* threshold.  Otherwise fall back
        to defaults.
        """
        session: Session = self._session_factory()
        try:
            # First check if there is an explicit ThresholdConfig row for this bucket,
            # or fall back to any explicit ThresholdConfig row for this camera
            config = (
                session.query(ThresholdConfig)
                .filter(
                    ThresholdConfig.camera_id == camera_id,
                    ThresholdConfig.time_bucket == bucket,
                )
                .first()
            )
            if config is None:
                config = (
                    session.query(ThresholdConfig)
                    .filter(ThresholdConfig.camera_id == camera_id)
                    .first()
                )
            if config is not None:
                return ThresholdSet(
                    camera_id=camera_id,
                    time_bucket=bucket,
                    person_count_warn=config.person_count_warn,
                    person_count_danger=config.person_count_danger,
                    brightness_warn=config.brightness_warn,
                    violence_threshold=getattr(config, "violence_threshold", settings.DEFAULT_VIOLENCE_THRESHOLD),
                    fall_threshold=getattr(config, "fall_threshold", settings.DEFAULT_FALL_THRESHOLD),
                    harassment_threshold=getattr(config, "harassment_threshold", 0.55),
                )

            # No explicit config — compute from historical data
            snapshots = (
                session.query(MetricSnapshot)
                .filter(MetricSnapshot.camera_id == camera_id)
                .order_by(MetricSnapshot.timestamp.desc())
                .limit(2000)
                .all()
            )

            if len(snapshots) >= 20:
                person_counts = [s.person_count for s in snapshots]
                pc_warn = max(int(np.percentile(person_counts, 90)), settings.DEFAULT_PERSON_COUNT_WARN)
                pc_danger = max(int(np.percentile(person_counts, 95)), settings.DEFAULT_PERSON_COUNT_DANGER)

                brightnesses = [
                    s.avg_brightness
                    for s in snapshots
                    if s.avg_brightness is not None
                ]
                b_warn = (
                    float(np.percentile(brightnesses, 10))
                    if brightnesses
                    else settings.DEFAULT_BRIGHTNESS_WARN
                )

                logger.info(
                    "Computed thresholds for %s/%s from %d records: "
                    "pc_warn=%d, pc_danger=%d, b_warn=%.1f",
                    camera_id,
                    bucket,
                    len(snapshots),
                    pc_warn,
                    pc_danger,
                    b_warn,
                )

                return ThresholdSet(
                    camera_id=camera_id,
                    time_bucket=bucket,
                    person_count_warn=pc_warn,
                    person_count_danger=pc_danger,
                    brightness_warn=b_warn,
                    violence_threshold=settings.DEFAULT_VIOLENCE_THRESHOLD,
                    fall_threshold=settings.DEFAULT_FALL_THRESHOLD,
                    harassment_threshold=0.55,
                )
        except Exception:
            logger.exception(
                "Error computing thresholds for %s/%s", camera_id, bucket
            )
        finally:
            session.close()

        # Fallback to defaults
        logger.info(
            "Using default thresholds for %s/%s", camera_id, bucket
        )
        return ThresholdSet(
            camera_id=camera_id,
            time_bucket=bucket,
            person_count_warn=settings.DEFAULT_PERSON_COUNT_WARN,
            person_count_danger=settings.DEFAULT_PERSON_COUNT_DANGER,
            brightness_warn=settings.DEFAULT_BRIGHTNESS_WARN,
            violence_threshold=settings.DEFAULT_VIOLENCE_THRESHOLD,
            fall_threshold=settings.DEFAULT_FALL_THRESHOLD,
            harassment_threshold=0.55,
        )
