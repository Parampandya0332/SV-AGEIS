"""Camera stream orchestration service.

Manages the lifecycle of camera streams by coordinating StreamReader
(threaded capture), VideoStreamProcessor (per-frame analysis), and
the downstream pipeline (threshold engine, event detector, event
classifier, alert manager).  Metrics updates are broadcast to
connected WebSocket clients in real time.
"""

import asyncio
import logging
import time
from typing import Any, Callable, Optional

import cv2
import numpy as np

from app.core.face_recognizer import DetectedFace
from app.core.video_processor import FrameMetrics, VideoStreamProcessor
from app.services.stream_reader import StreamReader

logger = logging.getLogger(__name__)
PREVIEW_FPS = 15
FACE_FPS = 8
PREVIEW_QUALITIES = {"low": (320, 45), "medium": (640, 65), "high": (960, 80)}


class CameraManager:
    """Orchestrates per-camera stream reading and analysis pipelines.

    Each active camera has:
      - a StreamReader that captures frames in a daemon thread
      - independent preview, face recognition, and event analysis tasks

    All pipeline dependencies are injected via the constructor so the
    manager stays decoupled from their concrete implementations.
    """

    def __init__(
        self,
        video_processor: VideoStreamProcessor,
        threshold_engine: Any,
        event_detector: Any,
        event_classifier: Any,
        alert_manager: Any,
        websocket_hub: Any,
        db_session_factory: Callable,
    ) -> None:
        self.video_processor = video_processor
        self.threshold_engine = threshold_engine
        self.event_detector = event_detector
        self.event_classifier = event_classifier
        self.alert_manager = alert_manager
        self.websocket_hub = websocket_hub
        self.db_session_factory = db_session_factory

        self.active_streams: dict[str, StreamReader] = {}
        self.processing_tasks: dict[str, asyncio.Task] = {}
        self.preview_tasks: dict[str, asyncio.Task] = {}
        self.face_tasks: dict[str, asyncio.Task] = {}
        self.latest_metrics: dict[str, FrameMetrics] = {}
        self._recognized_captures: dict[str, tuple[np.ndarray, float, list[DetectedFace]]] = {}
        self._metrics_capture_time: dict[str, float] = {}
        self.stream_quality: dict[str, str] = {} # Per-camera quality level: low, medium, high
        self.face_sightings: list[dict[str, Any]] = []
        self._last_sighting_time: dict[tuple[str, str], float] = {}

        # Throttle DB writes: one write per camera per this many seconds
        self._db_write_interval: float = 2.0
        self._last_db_write: dict[str, float] = {}

    # ------------------------------------------------------------------
    # Camera lifecycle
    # ------------------------------------------------------------------

    async def start_camera(self, camera_id: str, source: Any) -> bool:
        """Start capture and processing for a camera.

        Args:
            camera_id: Logical identifier for the camera.
            source: OpenCV-compatible source (file path, RTSP URL, etc.).

        Returns:
            True if the camera was started successfully; False otherwise.
        """
        if camera_id in self.active_streams:
            logger.warning("Camera %s is already active", camera_id)
            return False

        from app.config import settings
        reader = StreamReader(
            source=source,
            camera_id=camera_id,
            max_fps=max(PREVIEW_FPS, settings.PROCESSING_FPS),
        )

        if not reader.start():
            logger.error("Failed to start stream reader for camera %s", camera_id)
            return False

        self.active_streams[camera_id] = reader

        task = asyncio.create_task(
            self._processing_loop(camera_id),
            name=f"camera-process-{camera_id}",
        )
        self.processing_tasks[camera_id] = task
        self.face_tasks[camera_id] = asyncio.create_task(
            self._face_loop(camera_id, reader), name=f"camera-face-{camera_id}"
        )
        if self.websocket_hub is not None:
            self.preview_tasks[camera_id] = asyncio.create_task(
                self._preview_loop(camera_id, reader), name=f"camera-preview-{camera_id}"
            )

        logger.info("Camera %s started successfully", camera_id)
        return True

    async def stop_camera(self, camera_id: str) -> bool:
        """Stop capture and processing for a camera.

        Args:
            camera_id: Logical identifier for the camera.

        Returns:
            True if the camera was found and stopped; False otherwise.
        """
        if camera_id not in self.active_streams:
            logger.warning("Camera %s is not active", camera_id)
            return False

        # Cancel the processing task
        tasks = [
            task for task in (
                self.processing_tasks.pop(camera_id, None),
                self.preview_tasks.pop(camera_id, None),
                self.face_tasks.pop(camera_id, None),
            ) if task is not None
        ]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

        # Stop the stream reader
        reader = self.active_streams.pop(camera_id, None)
        if reader is not None:
            await asyncio.to_thread(reader.stop)

        # Clean up cached metrics
        self.latest_metrics.pop(camera_id, None)
        self._recognized_captures.pop(camera_id, None)
        self._metrics_capture_time.pop(camera_id, None)

        logger.info("Camera %s stopped", camera_id)
        return True

    # ------------------------------------------------------------------
    # Processing loop
    # ------------------------------------------------------------------

    async def _processing_loop(self, camera_id: str) -> None:
        """Continuously process frames from a camera's stream reader.

        For each iteration:
          1. Grab the latest frame from the StreamReader.
          2. Run it through the VideoStreamProcessor to get FrameMetrics.
          3. Persist metrics to the database.
          4. Run through the event pipeline (detector -> classifier -> alert).
          5. Broadcast the metrics update over WebSocket.
          6. Sleep until the next frame is due (1 / PROCESSING_FPS).
        """
        from app.config import settings
        interval = 1.0 / settings.PROCESSING_FPS
        last_frame_time = -1.0

        while True:
            try:
                loop_start = time.monotonic()

                reader = self.active_streams.get(camera_id)
                if reader is None or not reader.is_running:
                    logger.info(
                        "Stream reader for camera %s is no longer available",
                        camera_id,
                    )
                    break

                capture = self._recognized_captures.get(camera_id)
                if capture is None or capture[1] == last_frame_time:
                    await asyncio.sleep(min(interval, 1.0 / PREVIEW_FPS))
                    continue
                frame, last_frame_time, faces = capture

                # --- Per-frame analysis --------------------------------
                thresholds = (
                    self.threshold_engine.get_thresholds(camera_id)
                    if self.threshold_engine is not None
                    else None
                )
                metrics = await asyncio.to_thread(
                    self.video_processor.process_frame,
                    frame,
                    camera_id,
                    thresholds,
                    face_matches=faces,
                )
                self.latest_metrics[camera_id] = metrics
                self._metrics_capture_time[camera_id] = last_frame_time
                self._record_face_sightings(camera_id, metrics)

                if self.websocket_hub is not None:
                    await self._broadcast_metrics(camera_id, metrics)

                # --- Feed enrichment collector (post-alert Gemma) ------
                # push_violence_frame is a no-op if no collector is active
                if metrics.violence_detected:
                    self.alert_manager.push_violence_frame(
                        camera_id=camera_id,
                        frame=metrics.annotated_frame,
                        violence_confidence=metrics.violence_confidence,
                    )

                # --- Persist metrics to database -----------------------
                await self._persist_metrics(metrics)

                # --- Event pipeline -----------------------------------
                # Step 1: Detect threshold breaches with temporal smoothing
                event_packet = self.event_detector.detect(metrics)

                if event_packet is not None:
                    # Step 2: Classify the event
                    classified_event = self.event_classifier.classify(
                        event_packet,
                        frame=metrics.annotated_frame,
                        person_count=metrics.person_count,
                    )

                    # Step 3: Raise alert
                    await self.alert_manager.raise_alert(
                        classified_event,
                        annotated_frame=metrics.annotated_frame,
                    )

                # Sleep only for the remaining time to hit the target FPS
                elapsed = time.monotonic() - loop_start
                sleep_time = max(0.0, interval - elapsed)
                await asyncio.sleep(sleep_time)

            except asyncio.CancelledError:
                logger.info("Processing loop cancelled for camera %s", camera_id)
                break
            except Exception:
                logger.exception(
                    "Unexpected error in processing loop for camera %s",
                    camera_id,
                )
                await asyncio.sleep(interval)

    async def _face_loop(self, camera_id: str, reader: StreamReader) -> None:
        """Recognize the latest capture independently of the heavier event models."""
        from app.config import settings

        interval = 1.0 / max(FACE_FPS, settings.PROCESSING_FPS)
        last_frame_time = -1.0
        while reader.is_running:
            started_at = time.monotonic()
            capture = reader.get_latest_capture()
            if capture is not None and capture[1] != last_frame_time:
                frame, last_frame_time = capture
                try:
                    faces = await asyncio.to_thread(
                        self.video_processor.face_recognizer.detect_and_recognize, frame,
                    )
                except Exception:
                    logger.exception("Face recognition failed for camera %s", camera_id)
                    faces = []
                self._recognized_captures[camera_id] = (frame, last_frame_time, faces)
            await asyncio.sleep(max(0.0, started_at + interval - time.monotonic()))

    async def _preview_loop(self, camera_id: str, reader: StreamReader) -> None:
        """Send the newest JPEG without waiting for analytics or alert processing."""
        interval = 1.0 / PREVIEW_FPS
        last_frame_time = -1.0
        while reader.is_running:
            started_at = time.monotonic()
            capture = reader.get_latest_capture()
            if capture is not None and capture[1] != last_frame_time and self.websocket_hub.connections:
                frame, last_frame_time = capture
                height, width = frame.shape[:2]
                max_side, quality = PREVIEW_QUALITIES[self.stream_quality.get(camera_id, "medium")]
                try:
                    jpeg = await asyncio.to_thread(self._encode_preview, frame, max_side, quality)
                    if jpeg is not None:
                        overlay = self._preview_overlay(camera_id, last_frame_time, width, height)
                        await self.websocket_hub.send_frame(camera_id, jpeg, overlay)
                except Exception:
                    logger.exception("Failed to send preview for camera %s", camera_id)
            await asyncio.sleep(max(0.0, started_at + interval - time.monotonic()))

    @staticmethod
    def _encode_preview(frame: np.ndarray, max_side: int, quality: int) -> bytes | None:
        height, width = frame.shape[:2]
        scale = max_side / max(width, height)
        if scale < 1:
            frame = cv2.resize(
                frame, (max(1, round(width * scale)), max(1, round(height * scale))),
                interpolation=cv2.INTER_AREA,
            )
        ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        return encoded.tobytes() if ok else None

    def _preview_overlay(self, camera_id: str, captured_at: float, width: int, height: int) -> dict:
        def normalized(bbox):
            return [round(value / size, 4) for value, size in zip(bbox, (width, height, width, height))]

        capture = self._recognized_captures.get(camera_id)
        # A newer face result can finish while the current JPEG is encoding.
        reference_time = capture[1] if capture is not None else -1.0
        faces = capture[2] if capture is not None and abs(captured_at - reference_time) <= 0.5 else []
        metrics = self.latest_metrics.get(camera_id)
        metrics_at = self._metrics_capture_time.get(camera_id, -1.0)
        events = metrics.preview_events if metrics is not None and 0 <= captured_at - metrics_at <= 0.85 else []
        person_indices = [i for i, event in enumerate(events) if event.get("class_name") == "person"]
        recognized_indices = VideoStreamProcessor._recognized_person_boxes(
            [events[i]["bbox"] for i in person_indices], faces,
        )
        hidden_events = {person_indices[i] for i in recognized_indices}
        return {
            "aspectRatio": width / height,
            "faces": [
                {
                    "name": face.name,
                    "recognized": face.recognized,
                    "confidence": face.confidence if face.recognized else face.detection_confidence,
                    "bbox": normalized(face.bbox),
                }
                for face in faces
            ],
            "events": [
                {**event, "bbox": normalized(event["bbox"])}
                for i, event in enumerate(events) if i not in hidden_events
            ],
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _persist_metrics(self, metrics: FrameMetrics) -> None:
        """Write a FrameMetrics snapshot to the database (throttled).

        Only writes every _db_write_interval seconds per camera to avoid
        saturating SQLite on every frame.
        """
        import time as _time

        now = _time.monotonic()
        last = self._last_db_write.get(metrics.camera_id, 0.0)
        if now - last < self._db_write_interval:
            return
        self._last_db_write[metrics.camera_id] = now

        try:
            session = self.db_session_factory()
            try:
                from app.models import MetricSnapshot

                record = MetricSnapshot(
                    timestamp=metrics.timestamp,
                    camera_id=metrics.camera_id,
                    person_count=metrics.person_count,
                    lighting_status=metrics.lighting_status,
                    avg_brightness=metrics.avg_brightness,
                    gender_male_est=metrics.gender_male_est,
                    gender_female_est=metrics.gender_female_est,
                    violence_detected=metrics.violence_detected,
                    fall_detected=metrics.fall_detected,
                    harassment_detected=metrics.harassment_detected,
                    harassment_confidence=metrics.harassment_confidence,
                    detected_faces=metrics.detected_names,
                )
                session.add(record)
                session.commit()
            finally:
                session.close()
        except Exception:
            logger.exception("Failed to persist metrics for camera %s", metrics.camera_id)

    async def _broadcast_metrics(self, camera_id: str, metrics: FrameMetrics) -> None:
        """Push a metrics snapshot to all connected WebSocket clients."""
        try:
            payload = {
                "type": "metrics_update",
                "camera_id": camera_id,
                "metrics": {
                    "timestamp": metrics.timestamp.isoformat(),
                    "person_count": metrics.person_count,
                    "lighting_status": metrics.lighting_status,
                    "avg_brightness": metrics.avg_brightness,
                    "gender_male_est": metrics.gender_male_est,
                    "gender_female_est": metrics.gender_female_est,
                    "violence_detected": metrics.violence_detected,
                    "violence_confidence": round(float(metrics.violence_confidence or 0.0), 3),
                    "fall_detected": metrics.fall_detected,
                    "harassment_detected": metrics.harassment_detected,
                    "detected_names": metrics.detected_names,
                    "detected_faces": metrics.detected_faces,
                }
            }
            await self.websocket_hub.broadcast(payload)

        except Exception:
            logger.exception(
                "Failed to broadcast metrics for camera %s", camera_id
            )

    def update_stream_quality(self, camera_id: str, quality: str) -> bool:
        """Update the stream quality preference for a specific camera.
        
        Args:
            camera_id: The ID of the camera.
            quality: One of 'low', 'medium', 'high'.
        """
        if quality not in ["low", "medium", "high"]:
            logger.warning("Invalid quality setting requested: %s", quality)
            return False
        
        self.stream_quality[camera_id] = quality
        logger.info("Updated stream quality for %s to %s", camera_id, quality)
        return True

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def _record_face_sightings(self, camera_id: str, metrics: FrameMetrics) -> None:
        """Record recognized face sightings (throttled per person/camera)."""
        import time as _time

        if not metrics.detected_faces:
            return

        now = _time.time()
        for face in metrics.detected_faces:
            if not face.get("recognized"):
                continue
            name = face["name"]
            key = (camera_id, name)
            if now - self._last_sighting_time.get(key, 0.0) < 5.0:
                continue
            self._last_sighting_time[key] = now
            self.face_sightings.insert(
                0,
                {
                    "camera_id": camera_id,
                    "name": name,
                    "confidence": face.get("confidence", 0.0),
                    "timestamp": metrics.timestamp.isoformat(),
                },
            )
        if len(self.face_sightings) > 100:
            self.face_sightings = self.face_sightings[:100]

    def get_face_sightings(self, camera_id: Optional[str] = None, limit: int = 30) -> list[dict[str, Any]]:
        items = self.face_sightings
        if camera_id:
            items = [s for s in items if s["camera_id"] == camera_id]
        return items[:limit]

    def cleanup_camera(self, camera_id: str) -> None:
        """Clean up cached metrics and sightings for a deleted camera."""
        self.latest_metrics.pop(camera_id, None)
        self.stream_quality.pop(camera_id, None)
        self._last_db_write.pop(camera_id, None)
        self.face_sightings = [s for s in self.face_sightings if s["camera_id"] != camera_id]
        keys_to_drop = [k for k in self._last_sighting_time if k[0] == camera_id]
        for k in keys_to_drop:
            self._last_sighting_time.pop(k, None)

    def get_latest_metrics(self, camera_id: str) -> Optional[FrameMetrics]:
        """Return the most recent FrameMetrics for a camera, or None."""
        return self.latest_metrics.get(camera_id)

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    async def stop_all(self) -> None:
        """Stop all active cameras and clean up resources."""
        camera_ids = list(self.active_streams.keys())
        for camera_id in camera_ids:
            await self.stop_camera(camera_id)
        logger.info("All cameras stopped")
