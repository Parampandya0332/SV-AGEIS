"""Folder-based Face Detection & Recognition using OpenCV YuNet + SFace.

Automatically watches a target folder (default: ``known_faces/``). Any image
saved in that folder—either directly as ``<person_name>.jpg`` or inside a
subfolder ``<person_name>/<photo>.jpg``—is registered and recognized in real
time across webcam, RTSP, and uploaded CCTV video feeds.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
LIVE_DETECTION_MAX_SIDE = 768


@dataclass
class DetectedFace:
    """Single detected (and optionally recognized) face in a frame."""

    name: str
    recognized: bool
    confidence: float
    bbox: list[int]  # [x1, y1, x2, y2]
    detection_confidence: float | None = None


def _format_person_name(raw_name: str) -> str:
    """Convert a file stem or folder name into a clean display name."""
    cleaned = raw_name.strip()
    # Strip trailing copy indicators like _1, -2, (1) when naming multiple photos
    cleaned = re.sub(r"(?:[_\-]\d{1,2}|\s*\(\d+\))$", "", cleaned).strip()
    if not cleaned:
        cleaned = raw_name.strip()
    cleaned = re.sub(r"[_\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned.title() if cleaned else "Unknown"


class FaceRecognizer:
    """Real-time face detector and recognizer backed by a watched folder."""

    def __init__(
        self,
        known_faces_dir: str | Path,
        det_model_path: str | Path,
        rec_model_path: str | Path,
        match_threshold: float = 0.38,
        det_score_threshold: float = 0.65,
        scan_interval_seconds: float = 2.0,
    ) -> None:
        self.known_faces_dir = Path(known_faces_dir)
        self.known_faces_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_readme()

        self.det_model_path = Path(det_model_path)
        self.rec_model_path = Path(rec_model_path)
        self.match_threshold = match_threshold
        self.det_score_threshold = det_score_threshold
        self.scan_interval_seconds = scan_interval_seconds

        self._lock = threading.Lock()
        self._detector: Any = None
        self._recognizer: Any = None
        self._available = False

        # person_name -> {"embeddings": list[np.ndarray], "files": list[str]}
        self._gallery: dict[str, dict[str, Any]] = {}
        self._reference_names: list[str] = []
        self._reference_matrix = np.empty((0, 0), dtype=np.float32)
        self._failed_files: dict[str, str] = {}
        self._dir_signature: tuple[tuple[str, int, int], ...] = ()
        self._last_scan_time: float = 0.0

        self._init_models()
        self.reload(force=True)

    def _ensure_readme(self) -> None:
        readme = self.known_faces_dir / "README.txt"
        if not readme.exists():
            try:
                readme.write_text(
                    "SV-AGEIS Known Faces Folder\n"
                    "==========================\n\n"
                    "Save clear front-facing photos here to automatically recognize people\n"
                    "in live webcams, CCTV streams, and uploaded video footage.\n\n"
                    "Examples:\n"
                    "  known_faces/ved.jpg              -> Detects 'Ved'\n"
                    "  known_faces/param.png            -> Detects 'Param'\n"
                    "  known_faces/ved/photo1.jpg       -> Multiple angles for 'Ved'\n"
                    "  known_faces/ved/photo2.jpg\n\n"
                    "Changes are picked up automatically within ~2 seconds.\n",
                    encoding="utf-8",
                )
            except Exception as exc:
                logger.warning("Could not write known_faces README: %s", exc)

    def _init_models(self) -> None:
        if not self.det_model_path.exists() or not self.rec_model_path.exists():
            logger.warning(
                "Face recognition ONNX models not found (%s, %s). Face recognition disabled.",
                self.det_model_path,
                self.rec_model_path,
            )
            self._available = False
            return

        try:
            self._detector = cv2.FaceDetectorYN.create(
                str(self.det_model_path),
                "",
                (320, 320),
                self.det_score_threshold,
                0.3,
                5000,
            )
            self._recognizer = cv2.FaceRecognizerSF.create(
                str(self.rec_model_path),
                "",
            )
            self._available = True
            logger.info("YuNet + SFace face recognition initialized.")
        except Exception as exc:
            logger.exception("Failed to initialize YuNet/SFace models: %s", exc)
            self._available = False

    @property
    def is_available(self) -> bool:
        return self._available

    def _compute_dir_signature(self) -> tuple[tuple[str, int, int], ...]:
        entries: list[tuple[str, int, int]] = []
        if not self.known_faces_dir.exists():
            return ()
        for p in sorted(self.known_faces_dir.rglob("*")):
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
                try:
                    st = p.stat()
                    entries.append(
                        (str(p.relative_to(self.known_faces_dir)), st.st_mtime_ns, st.st_size)
                    )
                except OSError:
                    continue
        return tuple(entries)

    def _maybe_reload(self) -> None:
        now = time.monotonic()
        if now - self._last_scan_time < self.scan_interval_seconds:
            return
        self._last_scan_time = now
        sig = self._compute_dir_signature()
        if sig != self._dir_signature:
            self.reload(force=True)

    def reload(self, force: bool = False) -> dict[str, Any]:
        """Scan ``known_faces_dir`` and rebuild face embeddings."""
        with self._lock:
            sig = self._compute_dir_signature()
            if not force and sig == self._dir_signature:
                return self.get_summary_unlocked()

            self._dir_signature = sig
            self._last_scan_time = time.monotonic()
            new_gallery: dict[str, dict[str, Any]] = {}
            failed: dict[str, str] = {}

            if not self._available or not self.known_faces_dir.exists():
                self._gallery = {}
                self._reference_names = []
                self._reference_matrix = np.empty((0, 0), dtype=np.float32)
                self._failed_files = {}
                return self.get_summary_unlocked()

            for path in sorted(self.known_faces_dir.rglob("*")):
                if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    continue

                rel = path.relative_to(self.known_faces_dir)
                if len(rel.parts) >= 2:
                    raw_person = rel.parts[0]
                else:
                    raw_person = path.stem

                person_name = _format_person_name(raw_person)

                img = cv2.imread(str(path))
                if img is None or img.size == 0:
                    failed[str(rel)] = "Could not read image"
                    continue

                embedding = self._extract_primary_embedding(img)
                if embedding is None:
                    failed[str(rel)] = "No face detected in photo"
                    logger.warning("No face found in known_faces image: %s", rel)
                    continue

                entry = new_gallery.setdefault(
                    person_name,
                    {"embeddings": [], "files": []},
                )
                entry["embeddings"].append(embedding)
                entry["files"].append(str(rel).replace("\\", "/"))

            self._gallery = new_gallery
            self._reference_names = []
            embeddings = []
            for name, data in new_gallery.items():
                for embedding in data["embeddings"]:
                    self._reference_names.append(name)
                    embeddings.append(cv2.normalize(embedding, None).ravel())
            self._reference_matrix = np.stack(embeddings) if embeddings else np.empty((0, 0), dtype=np.float32)
            self._failed_files = failed
            logger.info(
                "Loaded known faces: %d person(s) [%s]",
                len(self._gallery),
                ", ".join(self._gallery.keys()) if self._gallery else "none",
            )
            return self.get_summary_unlocked()

    def _extract_primary_embedding(self, img: np.ndarray) -> np.ndarray | None:
        """Detect the largest face in a reference image and extract its SFace embedding."""
        h, w = img.shape[:2]
        max_dim = max(h, w)
        if max_dim > 1024:
            scale = 1024.0 / max_dim
            img = cv2.resize(
                img,
                (max(1, int(w * scale)), max(1, int(h * scale))),
                interpolation=cv2.INTER_AREA,
            )
            h, w = img.shape[:2]

        # Temporarily allow slightly lower detection score for static reference images
        self._detector.setScoreThreshold(0.55)
        try:
            self._detector.setInputSize((w, h))
            _, faces = self._detector.detect(img)
        finally:
            self._detector.setScoreThreshold(self.det_score_threshold)

        if faces is None or len(faces) == 0:
            return None

        # Pick largest face by bounding box area (w * h)
        best_face = max(faces, key=lambda f: float(f[2] * f[3]))
        aligned = self._recognizer.alignCrop(img, best_face)
        feat = self._recognizer.feature(aligned)
        return feat.copy()

    def detect_and_recognize(self, frame: np.ndarray) -> list[DetectedFace]:
        """Detect all faces in *frame* and match against registered known faces."""
        if not self._available or frame is None or frame.size == 0:
            return []

        self._maybe_reload()

        h, w = frame.shape[:2]
        if w < 16 or h < 16:
            return []

        proc_frame = frame
        if max(h, w) > LIVE_DETECTION_MAX_SIDE:
            scale = LIVE_DETECTION_MAX_SIDE / max(h, w)
            proc_frame = cv2.resize(
                frame,
                (max(16, round(w * scale)), max(16, round(h * scale))),
                interpolation=cv2.INTER_AREA,
            )
        ph, pw = proc_frame.shape[:2]
        # YuNet runs on the smaller image. SFace aligns using the original pixels.
        coordinate_scale = np.array([w / pw, h / ph] * 7 + [1], dtype=np.float32)

        results: list[DetectedFace] = []
        with self._lock:
            self._detector.setInputSize((pw, ph))
            _, faces = self._detector.detect(proc_frame)

            if faces is None or len(faces) == 0:
                return []

            for face in faces * coordinate_scale:
                fx, fy, fw, fh = face[0], face[1], face[2], face[3]
                x1 = max(0, int(fx))
                y1 = max(0, int(fy))
                x2 = min(w, int(fx + fw))
                y2 = min(h, int(fy + fh))

                best_name = "Unknown"
                best_score = 0.0
                recognized = False

                if self._reference_names:
                    aligned = self._recognizer.alignCrop(frame, face)
                    feature = cv2.normalize(self._recognizer.feature(aligned), None).ravel()
                    scores = self._reference_matrix @ feature
                    best_index = int(scores.argmax())
                    best_score = float(scores[best_index])
                    recognized = best_score >= self.match_threshold
                    if recognized:
                        best_name = self._reference_names[best_index]

                results.append(
                    DetectedFace(
                        name=best_name,
                        recognized=recognized,
                        confidence=round(best_score, 3) if recognized else 0.0,
                        bbox=[x1, y1, x2, y2],
                        detection_confidence=round(float(face[14]), 3),
                    )
                )

        return results

    def get_summary_unlocked(self) -> dict[str, Any]:
        persons = [
            {
                "name": name,
                "photo_count": len(data["embeddings"]),
                "files": data["files"],
            }
            for name, data in sorted(self._gallery.items())
        ]
        return {
            "available": self._available,
            "folder_path": str(self.known_faces_dir.resolve()),
            "match_threshold": self.match_threshold,
            "total_persons": len(persons),
            "persons": persons,
            "failed_files": dict(self._failed_files),
        }

    def get_summary(self) -> dict[str, Any]:
        self.reload(force=False)
        with self._lock:
            return self.get_summary_unlocked()

    def set_match_threshold(self, threshold: float) -> float:
        with self._lock:
            self.match_threshold = max(0.20, min(0.85, float(threshold)))
            return self.match_threshold
