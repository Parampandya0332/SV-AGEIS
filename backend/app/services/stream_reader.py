"""Threaded OpenCV capture with frame buffering.

Reads frames from a video source (file or RTSP stream) in a daemon
thread and exposes the latest frame for consumers.  A deque-based
buffer keeps only the two most recent frames so memory stays bounded
and consumers always get the freshest image.
"""

import logging
import time
import threading
from collections import deque
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class StreamReader:
    """Reads frames from a video source in a daemon thread.

    Attributes:
        source: OpenCV-compatible source identifier (file path or RTSP URL).
        camera_id: Logical identifier for the camera stream.
        max_fps: Maximum capture rate in frames per second.
    """

    def __init__(
        self,
        source: Any,
        camera_id: str,
        max_fps: int = 5,
    ) -> None:
        self.source = source
        self.camera_id = camera_id
        self.max_fps = max_fps

        self.cap: cv2.VideoCapture | None = None
        self.frame_buffer: deque[tuple[np.ndarray, float]] = deque(maxlen=2)
        self.running: bool = False
        self._thread: threading.Thread | None = None
        self._frame_count: int = 0
        self._is_video_file: bool = False
        self._frame_step: float = 1.0
        self._file_fps: float = 0.0

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> bool:
        """Open capture and start the background thread.

        Returns:
            True if the capture opened successfully and the thread was
            started; False otherwise.
        """
        try:
            # On Windows, try DirectShow backend first for webcams
            # (integer source 0, 1, etc.)
            if isinstance(self.source, int) or (
                isinstance(self.source, str) and self.source.isdigit()
            ):
                source_int = int(self.source)
                self._is_video_file = False
                self.cap = cv2.VideoCapture(source_int, cv2.CAP_DSHOW)
                if not self.cap.isOpened():
                    # Fallback to default backend
                    logger.debug("CAP_DSHOW failed for source %d, trying default", source_int)
                    self.cap = cv2.VideoCapture(source_int)
            else:
                src_str = str(self.source)
                is_network = src_str.lower().startswith(("rtsp://", "http://", "https://"))
                self._is_video_file = not is_network
                self.cap = cv2.VideoCapture(src_str)

            if not self.cap.isOpened():
                logger.error("Failed to open source: %s", self.source)
                return False

            self._frame_step = 1.0
            self._file_fps = max(0.0, float(self.max_fps))
            if self._is_video_file and self.max_fps > 0:
                src_fps = self.cap.get(cv2.CAP_PROP_FPS)
                if src_fps and 1.0 <= src_fps <= 120.0:
                    self._file_fps = src_fps
                    self._frame_step = max(1.0, src_fps / self.max_fps)

            self.running = True
            self._thread = threading.Thread(
                target=self._capture_loop,
                daemon=True,
                name=f"stream-reader-{self.camera_id}",
            )
            self._thread.start()
            logger.info(
                "Started stream reader for camera %s at up to %d FPS (file=%s, step=%.2f)",
                self.camera_id,
                self.max_fps,
                self._is_video_file,
                self._frame_step,
            )
            return True
        except Exception as exc:
            logger.error("Error starting stream reader for %s: %s", self.camera_id, exc)
            return False

    def _capture_loop(self) -> None:
        """Keep live capture current and publish frames at max_fps."""
        interval = 1.0 / self.max_fps if self.max_fps > 0 else 0.0
        next_live_frame = 0.0
        frame_step_remainder = 0.0

        while self.running:
            started_at = time.monotonic()
            if self.cap is None:
                break

            if self._is_video_file:
                ret, frame = self.cap.read()
            elif self.cap.grab():
                now = time.monotonic()
                if now < next_live_frame:
                    continue
                ret, frame = self.cap.retrieve()
                next_live_frame += interval
                if next_live_frame <= now:
                    next_live_frame = now + interval
            else:
                ret, frame = False, None

            if not ret:
                # Video files: loop back to start automatically.
                # Live streams: the feed has ended.
                if self._is_video_file:
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    frame_step_remainder = 0.0
                    time.sleep(0.05)
                    continue
                else:
                    logger.warning("Stream ended for camera %s", self.camera_id)
                    break

            self.frame_buffer.append((frame, time.monotonic()))
            self._frame_count += 1

            if self._is_video_file and self._file_fps > 0:
                # Fractional stepping preserves real-time playback at rates like 25 -> 15 FPS.
                frame_step = self._frame_step + frame_step_remainder
                frames_to_advance = int(frame_step + 1e-9)
                frame_step_remainder = frame_step - frames_to_advance
                for _ in range(frames_to_advance - 1):
                    if not self.running or self.cap is None:
                        break
                    if not self.cap.grab():
                        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        frame_step_remainder = 0.0
                        break
                next_frame_at = started_at + frames_to_advance / self._file_fps
                time.sleep(max(0.0, next_frame_at - time.monotonic()))

        self.running = False

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def get_latest_frame(self) -> np.ndarray | None:
        """Return the most recently captured frame, or None if unavailable."""
        capture = self.get_latest_capture()
        return capture[0] if capture is not None else None

    def get_latest_capture(self) -> tuple[np.ndarray, float] | None:
        """Return the latest frame and its monotonic capture time."""
        try:
            return self.frame_buffer[-1]
        except IndexError:
            return None

    def stop(self) -> None:
        """Signal the capture loop to stop and release resources."""
        self.running = False

        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

        logger.info(
            "Stopped stream reader for camera %s after %d frames",
            self.camera_id,
            self._frame_count,
        )

    @property
    def is_running(self) -> bool:
        """Whether the capture loop is currently active."""
        return self.running
