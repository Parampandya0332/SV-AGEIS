"""Event detector with temporal smoothing.

Compares FrameMetrics against ThresholdSet thresholds.  A ring buffer
per camera per metric provides temporal smoothing: a metric must be
elevated in at least *trigger_count* out of the last *window_size*
frames before an event is reported.  This prevents transient spikes
and flickering alerts.
"""

import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from app.config import settings
from app.core.video_processor import FrameMetrics
from app.pipeline.threshold_engine import ThresholdEngine, ThresholdSet

logger = logging.getLogger(__name__)


@dataclass
class EventPacket:
    """Packet emitted when one or more metrics breach thresholds."""

    camera_id: str
    timestamp: datetime
    elevated_metrics: dict[str, dict[str, Any]]
    severity_hints: dict[str, str]


class EventDetector:
    """Detect threshold breaches with temporal smoothing.

    Attributes:
        threshold_engine: Source of per-camera thresholds.
        window_size: Number of recent frames kept per metric.
        trigger_count: How many frames in the window must be elevated.
    """

    def __init__(
        self,
        threshold_engine: ThresholdEngine,
        window_size: int = settings.TEMPORAL_WINDOW_SIZE,
        trigger_count: int = settings.TEMPORAL_TRIGGER_COUNT,
    ) -> None:
        self.threshold_engine = threshold_engine
        self.window_size = window_size
        self.trigger_count = trigger_count

        # Ring buffers: camera_id -> metric_name -> deque of bools
        self._buffers: dict[str, dict[str, deque[bool]]] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def detect(self, metrics: FrameMetrics) -> Optional[EventPacket]:
        """Run threshold checks with temporal smoothing.

        Returns an EventPacket if at least one metric passes the
        temporal-smoothing gate, or ``None`` otherwise.
        """
        thresholds = self.threshold_engine.get_thresholds(
            metrics.camera_id, metrics.timestamp.hour
        )

        # Per-metric elevation checks (no smoothing yet)
        person_elevated = self._check_person_count(metrics, thresholds)
        lighting_elevated = self._check_lighting(metrics, thresholds)
        violence_elevated = self._check_violence(metrics, thresholds)
        fall_elevated = self._check_fall(metrics, thresholds)

        # Apply temporal smoothing.
        # IMPORTANT: Always push the true elevation state into the buffer first,
        # then check if the gate is open. This prevents the bug where elevated
        # frames that haven't yet hit trigger_count were recorded as False.
        elevated_metrics: dict[str, dict[str, Any]] = {}

        if self._temporal_gate(metrics.camera_id, "person_count", person_elevated is not None):
            if person_elevated is not None:
                elevated_metrics["person_count"] = person_elevated

        if self._temporal_gate(metrics.camera_id, "lighting", lighting_elevated is not None):
            if lighting_elevated is not None:
                elevated_metrics["lighting"] = lighting_elevated

        if self._temporal_gate(metrics.camera_id, "violence", violence_elevated is not None, custom_trigger=3):
            if violence_elevated is not None:
                elevated_metrics["violence"] = violence_elevated

        if self._temporal_gate(metrics.camera_id, "fall", fall_elevated is not None, custom_trigger=2):
            if fall_elevated is not None:
                elevated_metrics["fall"] = fall_elevated

        harassment_elevated = self._check_harassment(metrics, thresholds)
        if self._temporal_gate(metrics.camera_id, "harassment", harassment_elevated is not None, custom_trigger=3):
            if harassment_elevated is not None:
                elevated_metrics["harassment"] = harassment_elevated

        if not elevated_metrics:
            return None

        severity_hints = {
            k: v["level"] for k, v in elevated_metrics.items()
        }

        return EventPacket(
            camera_id=metrics.camera_id,
            timestamp=metrics.timestamp,
            elevated_metrics=elevated_metrics,
            severity_hints=severity_hints,
        )

    # ------------------------------------------------------------------
    # Per-metric checks
    # ------------------------------------------------------------------

    @staticmethod
    def _check_person_count(
        metrics: FrameMetrics, thresholds: ThresholdSet
    ) -> Optional[dict[str, Any]]:
        if metrics.person_count >= thresholds.person_count_danger:
            return {
                "value": metrics.person_count,
                "threshold": thresholds.person_count_danger,
                "level": "danger",
                "exceeded_by": metrics.person_count
                - thresholds.person_count_danger,
            }
        if metrics.person_count >= thresholds.person_count_warn:
            return {
                "value": metrics.person_count,
                "threshold": thresholds.person_count_warn,
                "level": "warning",
                "exceeded_by": metrics.person_count
                - thresholds.person_count_warn,
            }
        return None

    @staticmethod
    def _check_lighting(
        metrics: FrameMetrics, thresholds: ThresholdSet
    ) -> Optional[dict[str, Any]]:
        if metrics.lighting_status in ("Dark", "Slightly Dark"):
            return {
                "value": metrics.avg_brightness,
                "threshold": thresholds.brightness_warn,
                "level": "warning",
                "lighting_status": metrics.lighting_status,
            }
        return None

    @staticmethod
    def _check_violence(metrics: FrameMetrics, thresholds: ThresholdSet) -> Optional[dict[str, Any]]:
        if metrics.violence_detected and metrics.violence_confidence >= thresholds.violence_threshold:
            return {
                "value": metrics.violence_confidence,
                "threshold": thresholds.violence_threshold,
                "level": "danger",
                "label": "Violence Detected",
            }
        return None

    @staticmethod
    def _check_fall(metrics: FrameMetrics, thresholds: ThresholdSet) -> Optional[dict[str, Any]]:
        if metrics.fall_detected:
            if metrics.fall_confidence >= thresholds.fall_threshold:
                return {
                    "value": metrics.fall_confidence,
                    "threshold": thresholds.fall_threshold,
                    "level": "danger",
                    "label": "Fall Detected"
                }
            else:
                logger.debug(
                    "Fall detected locally (conf: %.2f) but below threshold (%.2f)",
                    metrics.fall_confidence, thresholds.fall_threshold
                )
        return None

    @staticmethod
    def _check_harassment(metrics: FrameMetrics, thresholds: ThresholdSet) -> Optional[dict[str, Any]]:
        # Check if the metrics contain harassment flags
        if hasattr(metrics, "harassment_detected") and metrics.harassment_detected:
            if metrics.harassment_confidence >= 0.4:
                level = "danger" if metrics.harassment_confidence >= thresholds.harassment_threshold else "warning"
                return {
                    "value": metrics.harassment_confidence,
                    "threshold": thresholds.harassment_threshold,
                    "level": level,
                    "label": "Harassment Detected"
                }
        return None

        return None

    # ------------------------------------------------------------------
    # Temporal smoothing
    # ------------------------------------------------------------------

    def _temporal_gate(
        self, camera_id: str, metric_name: str, is_elevated: bool, custom_trigger: int = None
    ) -> bool:
        """Return True if the metric passes the temporal-smoothing gate."""
        if camera_id not in self._buffers:
            self._buffers[camera_id] = {}
        if metric_name not in self._buffers[camera_id]:
            self._buffers[camera_id][metric_name] = deque(
                maxlen=self.window_size
            )

        buf = self._buffers[camera_id][metric_name]
        buf.append(is_elevated)

        # Need at least trigger_count elevated in the window
        required = custom_trigger if custom_trigger is not None else self.trigger_count
        return sum(buf) >= required

    def cleanup_camera(self, camera_id: str) -> None:
        """Remove temporal buffers for a deleted camera."""
        self._buffers.pop(camera_id, None)
