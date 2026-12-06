"""Main video processing module combining YOLOv8n detection with
lighting analysis and activity detection.

Provides FrameMetrics for structured per-frame results and
VideoStreamProcessor for end-to-end frame processing.
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import logging
from typing import Any, Optional

import cv2
import numpy as np
from ultralytics import YOLO

from app.config import settings
from app.core.face_recognizer import DetectedFace, FaceRecognizer
from app.core.lighting_analyzer import analyze_brightness
from app.core.pose_analyzer import PoseAnalyzer
from app.core.harassment_detector import ProximityHarassmentDetector
from app.core.violence_detector import ActionViolenceDetector

logger = logging.getLogger(__name__)


@dataclass
class FrameMetrics:
    """Structured metrics extracted from a single video frame."""

    timestamp: datetime
    camera_id: str
    person_count: int
    person_bboxes: list[list[float]]
    lighting_status: str
    avg_brightness: float
    violence_detected: bool
    violence_confidence: float
    fall_detected: bool
    fall_confidence: float
    gender_male_est: int
    gender_female_est: int
    harassment_confidence: float
    harassment_detected: bool
    annotated_frame: np.ndarray
    detected_faces: list[dict[str, Any]] = field(default_factory=list)
    detected_names: list[str] = field(default_factory=list)
    preview_events: list[dict[str, Any]] = field(default_factory=list)


class VideoStreamProcessor:
    """Processes video frames through YOLOv8n, lighting, and activity pipelines.

    Loads a YOLOv8n model on construction, runs a warmup inference,
    and exposes process_frame for per-frame analysis.
    """

    def __init__(self, model_path: str = "models/weights/best.pt") -> None:
        """Initialize models and run warmup."""
        root = Path(__file__).resolve().parent.parent.parent.parent
        
        # Primary Model
        resolved_path = root / model_path
        if not resolved_path.exists():
            resolved_path = Path(model_path)
            
        logger.info(f"Loading primary action model from: {resolved_path}")
        self.model = YOLO(str(resolved_path))
        
        # Standard Person Model
        logger.info("Loading standard person model from: yolov8n.pt")
        self.person_model = YOLO("yolov8n.pt")
        
        # Skeleton Fall Detector
        self.pose_analyzer = PoseAnalyzer()
        
        # Temporal Action Violence Detector
        self.action_violence_detector = ActionViolenceDetector()
        
        # Harassment Detector
        self.harassment_detector = ProximityHarassmentDetector()

        # Face Detection & Recognition (YuNet + SFace)
        faces_dir = root / settings.KNOWN_FACES_DIR
        det_model = root / settings.FACE_DETECTION_MODEL
        rec_model = root / settings.FACE_RECOGNITION_MODEL
        self.face_recognizer = FaceRecognizer(
            known_faces_dir=faces_dir,
            det_model_path=det_model,
            rec_model_path=rec_model,
            match_threshold=settings.FACE_MATCH_THRESHOLD,
        )
        
        self.device = "cpu"
        if self._cuda_available():
            try:
                dummy = np.zeros((640, 640, 3), dtype=np.uint8)
                self.model(dummy, verbose=False, device="cuda")
                self.person_model(dummy, verbose=False, device="cuda")
                self.device = "cuda"
                logger.info("YOLOv8 using device: cuda")
            except Exception as e:
                logger.warning(f"CUDA warmup failed: {e}. Falling back to CPU.")
                self.device = "cpu"

        if self.device == "cpu":
            dummy = np.zeros((640, 640, 3), dtype=np.uint8)
            self.model(dummy, verbose=False, device="cpu")
            self.person_model(dummy, verbose=False, device="cpu")

    @staticmethod
    def _cuda_available() -> bool:
        """Check whether a CUDA-capable GPU is accessible via PyTorch."""
        try:
            import torch
            return torch.cuda.is_available()
        except ImportError:
            return False

    def process_frame(
        self,
        frame: np.ndarray,
        camera_id: str,
        thresholds: Optional[Any] = None,
        *,
        face_matches: list[DetectedFace] | None = None,
    ) -> FrameMetrics:
        """Run full analysis on a single frame."""
        if face_matches is None:
            face_matches = self.face_recognizer.detect_and_recognize(frame)

        violence_threshold = (
            getattr(thresholds, "violence_threshold", None)
            if thresholds is not None
            else None
        ) or settings.DEFAULT_VIOLENCE_THRESHOLD
        fall_threshold = (
            getattr(thresholds, "fall_threshold", None)
            if thresholds is not None
            else None
        ) or settings.DEFAULT_FALL_THRESHOLD

        # Primary Multi-Task Model (0: fall, 1: nonviolence, 2: person, 3: violence)
        # Run at a low floor so lowering violence_threshold in UI works cleanly,
        # then filter against the camera's configured threshold below.
        yolo_conf_floor = min(0.25, float(violence_threshold))
        results = self.model(frame, conf=yolo_conf_floor, imgsz=640, verbose=False, device=self.device)

        # Dedicated Person Model (Class 0: person)
        person_results = self.person_model(frame, classes=[0], conf=0.4, imgsz=320, verbose=False, device=self.device)

        person_count = 0
        person_bboxes: list[list[float]] = []
        violence_detected = False
        violence_confidence = 0.0
        nonviolence_confidence = 0.0
        fall_detected = False
        fall_confidence = 0.0

        # Process Default Person Model for robust counting and MediaPipe crops
        if person_results and len(person_results) > 0:
            boxes = person_results[0].boxes
            if boxes is not None:
                for box in boxes:
                    xyxy = box.xyxy[0].cpu().numpy().tolist()
                    person_count += 1
                    person_bboxes.append(xyxy)
                    
        if results and len(results) > 0:
            boxes = results[0].boxes
            if boxes is not None:
                for box in boxes:
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])
                    cls_name = self.model.names.get(cls, "").lower()
                    if cls == 1 or cls_name == "nonviolence":
                        nonviolence_confidence = max(nonviolence_confidence, conf)
                    elif cls == 3 or cls_name == "violence":
                        violence_confidence = max(violence_confidence, conf)

        # Single-person guard & nonviolence comparison to suppress calm-scene false positives
        effective_violence_thresh = float(violence_threshold)
        if person_count < 2:
            effective_violence_thresh = max(effective_violence_thresh, 0.90)

        if (
            violence_confidence >= effective_violence_thresh
            and violence_confidence >= nonviolence_confidence
        ):
            violence_detected = True


        # Layer 2: MediaPipe Skeleton Fall Detection
        # Runs on ALL detected people — not gated by YOLO — so sudden health
        # collapses (cardiac arrest, fainting) are caught even when YOLO misses them.
        for xyxy in person_bboxes:
            x1, y1, x2, y2 = map(int, xyxy)
            h, w = frame.shape[:2]
            
            # Pad the bounding box slightly for better pose estimation context
            pad_x = int((x2 - x1) * 0.1)
            pad_y = int((y2 - y1) * 0.1)
            
            x1, y1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
            x2, y2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
            
            if x2 > x1 and y2 > y1:
                person_crop = frame[y1:y2, x1:x2]
                is_fall, p_conf = self.pose_analyzer.analyze_fall(person_crop)
                fall_confidence = max(fall_confidence, p_conf)
                if is_fall and p_conf >= fall_threshold:
                    fall_detected = True

                    
        # Layer 3: Temporal Violence Detection (only fires when person_count >= 2)
        is_violence, v_conf = self.action_violence_detector.analyze_frame(
            camera_id,
            frame,
            person_count,
            violence_threshold=float(violence_threshold),
        )
        if is_violence:
            violence_detected = True
            violence_confidence = max(violence_confidence, v_conf)


        avg_brightness, lighting_status = analyze_brightness(frame)
        
        male_count = int(person_count * 0.55)
        female_count = person_count - male_count

        # Layer 4: Proximity-based Sexual Harassment Detection
        harassment_detected, harassment_confidence = self.harassment_detector.analyze_frame(person_bboxes)

        # Layer 5: Face Detection & Recognition from known_faces folder
        detected_faces = [
            {
                "name": f.name,
                "recognized": f.recognized,
                "confidence": f.confidence,
                "bbox": f.bbox,
            }
            for f in face_matches
        ]
        detected_names: list[str] = []
        for f in face_matches:
            if f.recognized and f.name not in detected_names:
                detected_names.append(f.name)

        # Combine results for annotation
        preview_events: list[dict[str, Any]] = []
        annotated_frame = self.annotate_frame(
            frame,
            results,
            person_results,
            face_matches=face_matches,
            violence_threshold=effective_violence_thresh,
            fall_threshold=float(fall_threshold),
            draw_violence=violence_detected,
            draw_fall=fall_detected,
            preview_events=preview_events,
        )

        return FrameMetrics(
            timestamp=datetime.now(),
            camera_id=camera_id,
            person_count=person_count,
            person_bboxes=person_bboxes,
            lighting_status=lighting_status,
            avg_brightness=avg_brightness,
            violence_detected=violence_detected,
            violence_confidence=violence_confidence,
            fall_detected=fall_detected,
            fall_confidence=fall_confidence,
            gender_male_est=male_count,
            gender_female_est=female_count,
            harassment_confidence=harassment_confidence,
            harassment_detected=harassment_detected,
            annotated_frame=annotated_frame,
            detected_faces=detected_faces,
            detected_names=detected_names,
            preview_events=preview_events,
        )

    def annotate_frame(
        self,
        frame: np.ndarray,
        results: list,
        person_results: list = None,
        face_matches: list[DetectedFace] | None = None,
        violence_threshold: float | None = None,
        fall_threshold: float | None = None,
        draw_violence: bool = True,
        draw_fall: bool = True,
        preview_events: list[dict[str, Any]] | None = None,
    ) -> np.ndarray:
        """Draw event and person boxes plus face labels."""
        annotated = frame.copy()
        
        v_thresh = (
            float(violence_threshold)
            if violence_threshold is not None
            else settings.DEFAULT_VIOLENCE_THRESHOLD
        )
        fall_thresh = (
            float(fall_threshold)
            if fall_threshold is not None
            else settings.DEFAULT_FALL_THRESHOLD
        )

        # Draw Primary Model boxes
        if results and len(results) > 0:
            boxes = results[0].boxes
            if boxes is not None:
                colors = {0: (0, 165, 255), 1: (128, 128, 128), 2: (0, 255, 0), 3: (0, 0, 255)}
                for box in boxes:
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])
                    cls_name = self.model.names.get(cls, "").lower()
                    if (cls == 3 or cls_name == "violence"):
                        if draw_violence and conf >= v_thresh:
                            self._draw_box(annotated, box, colors, self.model.names, preview_events)
                    elif cls_name == "fall" and draw_fall and conf >= fall_thresh:
                        self._draw_box(annotated, box, colors, self.model.names, preview_events)

        # Match recognized faces to individual person boxes before drawing.
        if person_results and len(person_results) > 0:
            boxes = person_results[0].boxes
            if boxes is not None:
                person_boxes = [box for box in boxes if float(box.conf[0]) > 0.4]
                recognized_boxes = set()
                if face_matches:
                    person_bounds = [box.xyxy[0].cpu().tolist() for box in person_boxes]
                    recognized_boxes = self._recognized_person_boxes(person_bounds, face_matches)
                for index, box in enumerate(person_boxes):
                    if index not in recognized_boxes:
                        self._draw_box(annotated, box, {0: (0, 255, 0)}, {0: "person"}, preview_events)

        for face in face_matches or []:
            self._draw_face_label(annotated, face)

        return annotated

    @staticmethod
    def _recognized_person_boxes(
        person_bounds: list[list[float]], face_matches: list[DetectedFace]
    ) -> set[int]:
        """Associate each face with the closest person box around its head."""
        recognized_boxes: set[int] = set()
        for face in face_matches:
            if not face.recognized:
                continue
            fx1, fy1, fx2, fy2 = face.bbox
            center_x = (fx1 + fx2) / 2
            center_y = (fy1 + fy2) / 2
            candidates = []
            for index, (x1, y1, x2, y2) in enumerate(person_bounds):
                if x1 <= center_x <= x2 and y1 <= center_y <= y2 and x2 > x1 and y2 > y1:
                    horizontal_offset = abs(center_x - (x1 + x2) / 2) / (x2 - x1)
                    vertical_offset = abs((center_y - y1) / (y2 - y1) - 0.15)
                    candidates.append((horizontal_offset + vertical_offset, index))
            if candidates:
                recognized_boxes.add(min(candidates)[1])
        return recognized_boxes

    @staticmethod
    def _draw_face_label(img: np.ndarray, face: DetectedFace) -> None:
        x1, y1, x2, y2 = face.bbox
        color = (255, 200, 0) if face.recognized else (180, 180, 180)
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 1)
        label = f"{face.name} detected" if face.recognized else "Unknown"
        score = face.confidence if face.recognized else face.detection_confidence
        if score is not None:
            label = f"{label} ({score:.2f})"
        font = cv2.FONT_HERSHEY_SIMPLEX
        height, width = img.shape[:2]
        scale = min(0.60, max(0.40, width / 1500))
        (text_width, text_height), baseline = cv2.getTextSize(label, font, scale, 1)
        label_x = max(0, min((x1 + x2 - text_width) // 2, width - text_width - 6))
        label_height = text_height + baseline + 4
        label_y = y1 - label_height - 2
        if label_y < 0:
            label_y = max(0, min(y2 + 2, height - label_height))

        cv2.rectangle(
            img, (label_x, label_y),
            (label_x + text_width + 6, label_y + label_height), (28, 28, 28), -1,
        )
        cv2.putText(
            img, label, (label_x + 3, label_y + text_height + 2),
            font, scale, (245, 245, 245), 1, cv2.LINE_AA,
        )

    def _draw_box(self, img, box, color_map, name_map, preview_events=None):
        cls = int(box.cls[0])
        conf = float(box.conf[0])
        xyxy = box.xyxy[0].cpu().numpy()
        x1, y1, x2, y2 = map(int, xyxy)
        
        color = color_map.get(cls, (255, 255, 255))
        label = f"{name_map[cls]} {conf:.2f}"
        if preview_events is not None:
            preview_events.append({
                "bbox": [x1, y1, x2, y2],
                "label": label,
                "class_name": name_map[cls],
                "color": f"rgb({color[2]}, {color[1]}, {color[0]})",
            })
        
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        label_bottom = max(y1, th + baseline + 4)
        cv2.rectangle(img, (x1, label_bottom - th - baseline - 4), (x1 + tw, label_bottom), color, -1)
        cv2.putText(img, label, (x1, label_bottom - baseline - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
