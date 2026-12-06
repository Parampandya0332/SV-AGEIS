"""Alert lifecycle manager.

Creates alerts from ClassifiedEvents, stores them in-memory (and
optionally persists to the database), broadcasts state changes via
the WebSocket hub, and routes validated alerts to emergency services.
"""

import asyncio
import logging
import time
from datetime import datetime
from typing import Any, Optional

from app.config import settings
from app.pipeline.event_classifier import (
    ClassifiedEvent,
    EventCategory,
    Severity,
    SERVICE_ROUTING,
)

logger = logging.getLogger(__name__)


class AlertManager:
    """Manage alert lifecycle: create, validate, dismiss.

    Includes per-camera per-category cooldown to prevent alert spam
    for the same ongoing incident.

    Attributes:
        websocket_hub: Optional WebSocket hub for real-time broadcasts.
        db_session_factory: Optional callable to create DB sessions.
    """

    def __init__(
        self,
        websocket_hub: Any = None,
        db_session_factory: Any = None,
        cooldown_seconds: int = settings.ALERT_COOLDOWN_SECONDS,
    ) -> None:
        self.websocket_hub = websocket_hub
        self.db_session_factory = db_session_factory
        self._active_alerts: dict[str, dict[str, Any]] = {}
        self._counter: int = 0
        self._last_alert_time: dict[tuple[str, str], float] = {}
        self._cooldown_seconds = cooldown_seconds

        # Post-alert Gemma enrichment: per-camera frame collector
        # Key: camera_id, Value: {frames: [(conf, frame_ndarray)], alert_id: str, active: bool}
        self._frame_collectors: dict[str, dict[str, Any]] = {}

        # Violence incidents being silently collected (not yet alerted)
        # Key: camera_id — present means a collection window is active
        self._pending_incidents: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    def _is_on_cooldown(self, camera_id: str, category: str) -> bool:
        """Check if a (camera, category) pair is still in cooldown."""
        key = (camera_id, category)
        last = self._last_alert_time.get(key)
        if last is None:
            return False
        return (time.time() - last) < self._cooldown_seconds

    async def raise_alert(
        self,
        classified_event: ClassifiedEvent,
        annotated_frame: Any = None,
    ) -> Optional[dict[str, Any]]:
        """Create a new alert from a ClassifiedEvent and broadcast it.

        For violence/fight: starts a silent frame-collection window and fires
        ONE enriched alert at the end — no intermediate alerts shown.
        For all other categories: fires immediately with cooldown protection.
        """
        camera_id = classified_event.event_packet.camera_id
        category = classified_event.category.value

        # ── Violence: silent collect → single Gemma-enriched alert ──────
        if category in ("violence", "fight"):
            # If a window is already open for this camera, feed the frame
            # silently and return — the task will fire the final alert.
            if camera_id in self._pending_incidents:
                return None

            # Cooldown prevents immediately re-opening after a window closes
            if self._is_on_cooldown(camera_id, category):
                return None

            # Open collection window
            self._pending_incidents[camera_id] = classified_event
            asyncio.create_task(
                self._violence_incident_task(camera_id, classified_event)
            )
            logger.info(
                "Violence incident detected on %s — collecting frames silently",
                camera_id,
            )
            return None

        # ── All other categories: fire immediately ───────────────────────
        if self._is_on_cooldown(camera_id, category):
            logger.debug(
                "Alert for %s/%s on cooldown — skipping",
                camera_id, category,
            )
            return None

        return await self._do_raise_alert(classified_event, annotated_frame)

    async def _do_raise_alert(
        self,
        classified_event: ClassifiedEvent,
        annotated_frame: Any = None,
    ) -> Optional[dict[str, Any]]:
        camera_id = classified_event.event_packet.camera_id
        category = classified_event.category.value
        
        # Mark this pair as just alerted
        self._last_alert_time[(camera_id, category)] = time.time()

        import uuid
        alert_id = f"ALT-{uuid.uuid4().hex[:6].upper()}"

        frame_bytes: Optional[bytes] = None
        if annotated_frame is not None:
            frame_bytes = self._encode_frame(annotated_frame)

        alert: dict[str, Any] = {
            "id": alert_id,
            "camera_id": classified_event.event_packet.camera_id,
            "timestamp": classified_event.event_packet.timestamp.isoformat(),
            "category": classified_event.category.value,
            "severity": classified_event.severity.value,
            "description": classified_event.description,
            "recommended_action": classified_event.recommended_action,
            "status": "pending_validation",
            "operator_id": None,
            "dispatched_service": classified_event.dispatched_service,
            "validated_at": None,
            "elevated_metrics": classified_event.event_packet.elevated_metrics,
            "gemma_confidence": classified_event.gemma_confidence,
            "gemma_rationale": classified_event.gemma_rationale,
            "frame_base64": None,  # Will be populated below if frame exists
        }

        if annotated_frame is not None:
            # We use base64 for the alert object in memory/DB
            import cv2
            import base64
            _, buffer = cv2.imencode(".jpg", annotated_frame)
            alert["frame_base64"] = base64.b64encode(buffer).decode("utf-8")

        self._active_alerts[alert_id] = alert

        # Persist to database
        self._persist_alert(alert)

        # Broadcast via WebSocket
        if self.websocket_hub is not None:
            await self.websocket_hub.broadcast(
                {"type": "new_alert", "alert": alert}
            )
            if classified_event.severity == Severity.RED:
                await self.websocket_hub.broadcast(
                    {"type": "critical_alarm", "alert_id": alert_id}
                )

        logger.info(
            "Alert %s raised: %s/%s for camera %s",
            alert_id,
            classified_event.category.value,
            classified_event.severity.value,
            classified_event.event_packet.camera_id,
        )

        return alert

    # ------------------------------------------------------------------
    # Post-alert Gemma enrichment
    # ------------------------------------------------------------------

    def push_violence_frame(
        self,
        camera_id: str,
        frame,
        violence_confidence: float,
    ) -> None:
        """Called by CameraManager on every frame during an active violence incident.

        Stores up to MAX_COLLECT_FRAMES (50) frames ranked by confidence.
        Only active while a collector is running for this camera.
        """
        collector = self._frame_collectors.get(camera_id)
        if collector is None or not collector["active"]:
            return

        frames: list = collector["frames"]
        frames.append((violence_confidence, id(frame), frame))  # id() avoids == comparison on ndarray

        # Keep only the top-50 by confidence (drop lowest when full)
        if len(frames) > collector["max_frames"]:
            frames.sort(key=lambda x: x[0], reverse=True)
            collector["frames"] = frames[: collector["max_frames"]]

    async def _violence_incident_task(
        self,
        camera_id: str,
        classified_event: ClassifiedEvent,
        collect_seconds: float = 10.0,
        max_frames: int = 50,
    ) -> None:
        """Silent collection window for violence incidents.

        Collects up to max_frames over collect_seconds, picks the
        highest-confidence frame, runs Gemma on it, then fires ONE
        alert.  Nothing is shown in the UI until this task completes.
        """
        camera_id_log = camera_id

        # ── Phase 1: open collector and wait ────────────────────────────
        self._frame_collectors[camera_id] = {
            "active": True,
            "frames": [],
            "max_frames": max_frames,
        }
        logger.info(
            "Violence collection window open for %s (%.0fs / %d frames)",
            camera_id_log, collect_seconds, max_frames,
        )

        await asyncio.sleep(collect_seconds)

        # Close the pending marker so new detections can start a new window later
        self._pending_incidents.pop(camera_id, None)
        collector = self._frame_collectors.pop(camera_id, None)
        if collector:
            collector["active"] = False

        frames: list = collector["frames"] if collector else []

        # ── Phase 2: choose best frame ───────────────────────────────────
        best_frame = None
        if frames:
            frames.sort(key=lambda x: x[0], reverse=True)
            best_conf, _, best_frame = frames[0]
            logger.info(
                "Violence window closed for %s — best frame conf=%.2f from %d candidates",
                camera_id_log, best_conf, len(frames),
            )
        else:
            logger.warning(
                "Violence window closed for %s with no frames — firing with initial frame",
                camera_id_log,
            )

        # ── Phase 3: Gemma on best frame ─────────────────────────────────
        gemma_result = None
        if best_frame is not None:
            try:
                gemma_result = await asyncio.to_thread(
                    self._classify_frame_with_gemma, best_frame
                )
                if gemma_result is not None:
                    # Mutate the dataclass so _do_raise_alert picks up Gemma data
                    classified_event.gemma_confidence = gemma_result.confidence
                    classified_event.gemma_rationale = gemma_result.rationale
                    logger.info(
                        "Gemma result for %s: %s (%.0f%%)",
                        camera_id_log,
                        gemma_result.classification,
                        gemma_result.confidence * 100,
                    )
            except Exception:
                logger.exception(
                    "Gemma failed for violence incident on %s", camera_id_log
                )

        # ── Phase 4: fire ONE alert with best frame + Gemma data ─────────
        category = classified_event.category.value
        self._last_alert_time[(camera_id, category)] = time.time()
        await self._do_raise_alert(classified_event, annotated_frame=best_frame)


    def _classify_frame_with_gemma(self, frame):
        """Synchronous Gemma call — run inside asyncio.to_thread."""
        try:
            from app.core.gemma_vision import GemmaVisionClient
            from app.config import settings
            client = GemmaVisionClient(
                model_name=settings.GEMMA_MODEL_NAME,
                use_api=settings.GEMMA_USE_API,
                api_endpoint=settings.GEMMA_API_ENDPOINT if settings.GEMMA_USE_API else None,
                api_key=settings.GEMMA_API_KEY if settings.GEMMA_USE_API else None,
            )
            return client.classify_frame(frame, person_count=2, proximity_status="Violence incident")
        except Exception as e:
            logger.error("Gemma classification error in enrichment: %s", e)
            return None



    # ------------------------------------------------------------------
    # Validate / Dismiss
    # ------------------------------------------------------------------

    async def validate_alert(
        self, alert_id: str, operator_id: str
    ) -> Optional[dict[str, Any]]:
        """Validate an alert and route it to emergency services."""
        alert = self.get_alert(alert_id)
        if alert is None:
            return None

        alert["status"] = "validated"
        alert["operator_id"] = operator_id
        alert["validated_at"] = datetime.utcnow().isoformat()

        # Route based on category
        category = alert.get("category", "")
        try:
            cat_enum = EventCategory(category)
            alert["dispatched_service"] = SERVICE_ROUTING.get(
                cat_enum, "Police Patrol"
            )
        except ValueError:
            alert["dispatched_service"] = "Police Patrol"

        self._update_alert_in_db(alert)

        if self.websocket_hub is not None:
            await self.websocket_hub.broadcast(
                {
                    "type": "alert_validated",
                    "alert_id": alert_id,
                    "service": alert["dispatched_service"],
                }
            )

        logger.info(
            "Alert %s validated by %s -> %s",
            alert_id,
            operator_id,
            alert["dispatched_service"],
        )

        return alert

    async def dismiss_alert(
        self, alert_id: str, operator_id: str
    ) -> Optional[dict[str, Any]]:
        """Dismiss an alert as a false positive."""
        alert = self.get_alert(alert_id)
        if alert is None:
            return None

        alert["status"] = "dismissed"
        alert["operator_id"] = operator_id

        self._update_alert_in_db(alert)

        if self.websocket_hub is not None:
            await self.websocket_hub.broadcast(
                {"type": "alert_dismissed", "alert_id": alert_id}
            )

        logger.info("Alert %s dismissed by %s", alert_id, operator_id)
        return alert

    def cleanup_camera(self, camera_id: str) -> None:
        """Clean up in-memory state for a deleted camera."""
        self._pending_incidents.pop(camera_id, None)
        collector = self._frame_collectors.pop(camera_id, None)
        if collector:
            collector["active"] = False
        to_remove = [aid for aid, a in self._active_alerts.items() if a.get("camera_id") == camera_id]
        for aid in to_remove:
            self._active_alerts.pop(aid, None)
        keys_to_remove = [k for k in self._last_alert_time if k[0] == camera_id]
        for k in keys_to_remove:
            self._last_alert_time.pop(k, None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def get_alert(self, alert_id: str) -> Optional[dict[str, Any]]:
        """Return alert from memory cache, falling back to DB on miss."""
        if alert_id in self._active_alerts:
            return self._active_alerts[alert_id]
        return self._load_alert_from_db(alert_id)

    def _load_alert_from_db(self, alert_id: str) -> Optional[dict[str, Any]]:
        """Load a persisted alert from DB into the in-memory cache."""
        if self.db_session_factory is None:
            return None
        try:
            session = self.db_session_factory()
            from app.models import Alert as AlertModel
            db_alert = (
                session.query(AlertModel)
                .filter(AlertModel.id == alert_id, AlertModel.category != "fire")
                .first()
            )
            session.close()
            if db_alert is None:
                return None
            alert: dict[str, Any] = {
                "id": db_alert.id,
                "camera_id": db_alert.camera_id,
                "timestamp": db_alert.timestamp.isoformat() if db_alert.timestamp else None,
                "category": db_alert.category,
                "severity": db_alert.severity,
                "description": db_alert.description,
                "recommended_action": db_alert.recommended_action,
                "status": db_alert.status,
                "operator_id": db_alert.operator_id,
                "dispatched_service": db_alert.dispatched_service,
                "validated_at": db_alert.validated_at.isoformat() if db_alert.validated_at else None,
                "elevated_metrics": db_alert.elevated_metrics,
                "gemma_confidence": db_alert.gemma_confidence,
                "gemma_rationale": db_alert.gemma_rationale,
                "frame_base64": db_alert.frame_base64,
            }
            # Warm the in-memory cache so subsequent calls are instant
            self._active_alerts[alert_id] = alert
            return alert
        except Exception:
            logger.exception("Failed to load alert %s from DB", alert_id)
            return None

    def get_active_alerts(
        self,
        severity: Optional[str] = None,
        status: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Return alerts from DB (authoritative source), falling back to in-memory cache."""
        if self.db_session_factory is not None:
            try:
                session = self.db_session_factory()
                from app.models import Alert as AlertModel
                # Keep legacy records on disk while omitting the retired alert category.
                query = (
                    session.query(AlertModel)
                    .filter(AlertModel.category != "fire")
                    .order_by(AlertModel.timestamp.desc())
                )
                db_alerts = query.all()
                session.close()
                results = []
                for db_alert in db_alerts:
                    # Use in-memory version if available (may have unsaved state)
                    if db_alert.id in self._active_alerts:
                        results.append(self._active_alerts[db_alert.id])
                    else:
                        alert = {
                            "id": db_alert.id,
                            "camera_id": db_alert.camera_id,
                            "timestamp": db_alert.timestamp.isoformat() if db_alert.timestamp else None,
                            "category": db_alert.category,
                            "severity": db_alert.severity,
                            "description": db_alert.description,
                            "recommended_action": db_alert.recommended_action,
                            "status": db_alert.status,
                            "operator_id": db_alert.operator_id,
                            "dispatched_service": db_alert.dispatched_service,
                            "validated_at": db_alert.validated_at.isoformat() if db_alert.validated_at else None,
                            "elevated_metrics": db_alert.elevated_metrics,
                            "gemma_confidence": db_alert.gemma_confidence,
                            "gemma_rationale": db_alert.gemma_rationale,
                            "frame_base64": db_alert.frame_base64,
                        }
                        results.append(alert)
                if severity is not None:
                    results = [a for a in results if a.get("severity") == severity]
                if status is not None:
                    results = [a for a in results if a.get("status") == status]
                return results
            except Exception:
                logger.exception("Failed to load alerts from DB — falling back to in-memory cache")

        # Fallback: return whatever is in memory
        alerts = list(self._active_alerts.values())
        if severity is not None:
            alerts = [a for a in alerts if a.get("severity") == severity]
        if status is not None:
            alerts = [a for a in alerts if a.get("status") == status]
        return alerts

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------

    def _persist_alert(self, alert: dict[str, Any]) -> None:
        if self.db_session_factory is None:
            return
        try:
            session = self.db_session_factory()
            from app.models import Alert as AlertModel

            # Ensure timestamp is a datetime object
            timestamp = alert["timestamp"]
            if isinstance(timestamp, str):
                from datetime import datetime as dt_internal
                timestamp = dt_internal.fromisoformat(timestamp)

            db_alert = AlertModel(
                id=alert["id"],
                camera_id=alert["camera_id"],
                timestamp=timestamp,
                category=alert["category"],
                severity=alert["severity"],
                description=alert["description"],
                recommended_action=alert.get("recommended_action"),
                status=alert["status"],
                elevated_metrics=alert.get("elevated_metrics"),
                gemma_confidence=alert.get("gemma_confidence"),
                gemma_rationale=alert.get("gemma_rationale"),
                frame_base64=alert.get("frame_base64"),
            )
            session.add(db_alert)
            session.commit()
            session.close()
        except Exception:
            logger.exception("Failed to persist alert %s", alert["id"])

    def _update_alert_in_db(self, alert: dict[str, Any]) -> None:
        if self.db_session_factory is None:
            return
        try:
            session = self.db_session_factory()
            from app.models import Alert as AlertModel
            from datetime import datetime as dt

            db_alert = (
                session.query(AlertModel)
                .filter(AlertModel.id == alert["id"])
                .first()
            )
            if db_alert is not None:
                db_alert.status = alert["status"]
                db_alert.operator_id = alert.get("operator_id")
                db_alert.dispatched_service = alert.get("dispatched_service")
                if alert.get("validated_at"):
                    v_at = alert["validated_at"]
                    if isinstance(v_at, str):
                        from datetime import datetime as dt_internal
                        v_at = dt_internal.fromisoformat(v_at)
                    db_alert.validated_at = v_at
                session.commit()
            session.close()
        except Exception:
            logger.exception(
                "Failed to update alert %s in DB", alert["id"]
            )

    # ------------------------------------------------------------------
    # Frame encoding
    # ------------------------------------------------------------------

    @staticmethod
    def _encode_frame(frame: Any) -> Optional[bytes]:
        """JPEG-encode an OpenCV frame for WebSocket transmission."""
        try:
            import cv2

            ret, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ret:
                return buf.tobytes()
        except Exception:
            logger.exception("Failed to encode frame")
        return None
