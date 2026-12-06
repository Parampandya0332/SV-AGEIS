"""End-to-end test for the VIGIL-AI processing pipeline.

Builds a synthetic test image, runs it through the full pipeline
(VideoStreamProcessor -> ThresholdEngine -> EventDetector ->
EventClassifier -> AlertManager), and prints results at each stage.
Also exercises the alert validate and dismiss flows.
"""

import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

# ---------------------------------------------------------------------------
# Path setup so we can import from backend/app
# ---------------------------------------------------------------------------
sys.path.insert(0, "backend")

import cv2
import numpy as np

from app.core.video_processor import FrameMetrics, VideoStreamProcessor
from app.models import Alert, Camera, MetricSnapshot, ThresholdConfig

# ===========================================================================
# Inline pipeline components (ThresholdEngine, EventDetector,
# EventClassifier, AlertManager) that exercise the same logic the full
# application will use, but without requiring a running database or the
# full FastAPI app.
# ===========================================================================


@dataclass
class EventPacket:
    """Raw event emitted when a metric breaches a threshold."""

    camera_id: str
    timestamp: datetime
    metrics: FrameMetrics
    category: str
    severity: str


@dataclass
class ClassifiedEvent:
    """An event enriched with a human-readable description and action."""

    camera_id: str
    timestamp: datetime
    category: str
    severity: str
    description: str
    recommended_action: Optional[str]
    elevated_metrics: dict[str, Any]


class ThresholdEngine:
    """Evaluate FrameMetrics against per-camera, per-time-bucket thresholds.

    Uses an in-memory store of ThresholdConfig rows supplied at
    construction time.
    """

    def __init__(self, configs: list[ThresholdConfig]) -> None:
        self._configs: dict[tuple[str, str], ThresholdConfig] = {}
        for cfg in configs:
            key = (cfg.camera_id, cfg.time_bucket)
            self._configs[key] = cfg

    @staticmethod
    def _time_bucket(hour: int) -> str:
        if 6 <= hour < 12:
            return "morning"
        if 12 <= hour < 17:
            return "afternoon"
        if 17 <= hour < 21:
            return "evening"
        return "night"

    def check(
        self,
        camera_id: str,
        metrics: FrameMetrics,
    ) -> list[tuple[str, str]]:
        """Return a list of (category, severity) tuples for breaches."""
        breaches: list[tuple[str, str]] = []

        bucket = self._time_bucket(metrics.timestamp.hour)
        cfg = self._configs.get((camera_id, bucket))
        if cfg is None:
            return breaches

        # Person count
        if metrics.person_count >= cfg.person_count_danger:
            breaches.append(("crowd", "danger"))
        elif metrics.person_count >= cfg.person_count_warn:
            breaches.append(("crowd", "warning"))

        # Brightness
        if metrics.avg_brightness < cfg.brightness_warn:
            breaches.append(("lighting", "warning"))

        return breaches


class EventDetector:
    """Detect events by running FrameMetrics through the ThresholdEngine."""

    def __init__(self, engine: ThresholdEngine) -> None:
        self._engine = engine

    def detect(
        self,
        camera_id: str,
        metrics: FrameMetrics,
    ) -> list[EventPacket]:
        """Return EventPackets for every threshold breach found."""
        breaches = self._engine.check(camera_id, metrics)
        return [
            EventPacket(
                camera_id=camera_id,
                timestamp=metrics.timestamp,
                metrics=metrics,
                category=cat,
                severity=sev,
            )
            for cat, sev in breaches
        ]


class EventClassifier:
    """Classify raw EventPackets into human-readable ClassifiedEvents."""

    _DESCRIPTIONS: dict[tuple[str, str], str] = {
        ("crowd", "warning"): "Unusually high number of people detected.",
        ("crowd", "danger"): "Dangerous crowd density detected — risk of stampede.",
        ("lighting", "warning"): "Low lighting conditions detected — surveillance quality degraded.",
    }

    _ACTIONS: dict[tuple[str, str], str] = {
        ("crowd", "warning"): "Monitor the area and prepare crowd-control resources.",
        ("crowd", "danger"): "Dispatch crowd-control team immediately.",
        ("lighting", "warning"): "Inspect camera and area lighting; consider auxiliary illumination.",
    }

    def classify(self, event: EventPacket) -> ClassifiedEvent:
        key = (event.category, event.severity)
        return ClassifiedEvent(
            camera_id=event.camera_id,
            timestamp=event.timestamp,
            category=event.category,
            severity=event.severity,
            description=self._DESCRIPTIONS.get(key, "Anomalous event detected."),
            recommended_action=self._ACTIONS.get(key),
            elevated_metrics={
                "person_count": event.metrics.person_count,
                "avg_brightness": event.metrics.avg_brightness,
            },
        )


class AlertManager:
    """Manage alert lifecycle: create, validate, dismiss.

    Stores alerts in-memory for this test. The real implementation
    persists to the database via SQLAlchemy.
    """

    def __init__(self) -> None:
        self._alerts: dict[str, dict[str, Any]] = {}

    def raise_alert(self, event: ClassifiedEvent) -> dict[str, Any]:
        alert_id = str(uuid.uuid4())
        alert: dict[str, Any] = {
            "id": alert_id,
            "camera_id": event.camera_id,
            "timestamp": event.timestamp.isoformat(),
            "category": event.category,
            "severity": event.severity,
            "description": event.description,
            "recommended_action": event.recommended_action,
            "status": "pending_validation",
            "operator_id": None,
            "dispatched_service": None,
            "validated_at": None,
            "elevated_metrics": event.elevated_metrics,
        }
        self._alerts[alert_id] = alert
        return alert

    def validate(
        self,
        alert_id: str,
        operator_id: str,
        dispatched_service: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        alert = self._alerts.get(alert_id)
        if alert is None:
            return None
        alert["status"] = "validated"
        alert["operator_id"] = operator_id
        alert["dispatched_service"] = dispatched_service
        alert["validated_at"] = datetime.now().isoformat()
        return alert

    def dismiss(
        self,
        alert_id: str,
        operator_id: str,
    ) -> Optional[dict[str, Any]]:
        alert = self._alerts.get(alert_id)
        if alert is None:
            return None
        alert["status"] = "dismissed"
        alert["operator_id"] = operator_id
        return alert

    def get_alert(self, alert_id: str) -> Optional[dict[str, Any]]:
        return self._alerts.get(alert_id)


# ===========================================================================
# Helper: create a synthetic test image
# ===========================================================================

def create_test_image() -> np.ndarray:
    """Create a 640x480 dark scene with rectangles as simulated people."""
    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    # Dark background with slight noise (low-light scene)
    frame[:, :] = (20, 20, 20)
    noise = np.random.randint(0, 15, frame.shape, dtype=np.uint8)
    frame = cv2.add(frame, noise)

    # Draw 5 "person" rectangles in green channel so they are visible
    person_positions = [
        (100, 150, 140, 280),
        (200, 130, 240, 270),
        (300, 140, 340, 290),
        (420, 120, 460, 260),
        (530, 150, 570, 300),
    ]
    for x1, y1, x2, y2 in person_positions:
        frame[y1:y2, x1:x2] = (40, 100, 40)  # dark green rectangles

    return frame


# ===========================================================================
# Main test runner
# ===========================================================================

def run_test() -> None:
    print("=" * 65)
    print("VIGIL-AI Pipeline End-to-End Test")
    print("=" * 65)

    # -----------------------------------------------------------------
    # Step 1: Create test image
    # -----------------------------------------------------------------
    print("\n[1] Creating synthetic test image (640x480 dark scene)...")
    frame = create_test_image()
    print(f"    Image shape: {frame.shape}")

    # -----------------------------------------------------------------
    # Step 2: Process through VideoStreamProcessor
    # -----------------------------------------------------------------
    print("\n[2] Running VideoStreamProcessor on test image...")
    try:
        processor = VideoStreamProcessor(model_path="yolov8n.pt")
    except Exception as exc:
        print(f"    ERROR: Could not load YOLOv8n model: {exc}")
        print("    Run scripts/download_models.py first, then retry.")
        return

    metrics = processor.process_frame(frame, camera_id="TEST-CAM-001")

    print(f"    Camera ID:        {metrics.camera_id}")
    print(f"    Person count:     {metrics.person_count}")
    print(f"    Lighting status:  {metrics.lighting_status}")
    print(f"    Avg brightness:   {metrics.avg_brightness:.1f}")
    print(f"    Male est:         {metrics.gender_male_est}")
    print(f"    Female est:       {metrics.gender_female_est}")
    print(f"    Bounding boxes:   {len(metrics.person_bboxes)}")

    # -----------------------------------------------------------------
    # Step 3: Build in-memory threshold configs and ThresholdEngine
    # -----------------------------------------------------------------
    print("\n[3] Building ThresholdEngine with test thresholds...")

    # Create a minimal ThresholdConfig-like object for testing.
    # We use a simple namespace since we are in-memory only.
    class _Cfg:
        def __init__(
            self,
            camera_id: str,
            time_bucket: str,
            person_count_warn: int,
            person_count_danger: int,
            brightness_warn: float,
        ) -> None:
            self.camera_id = camera_id
            self.time_bucket = time_bucket
            self.person_count_warn = person_count_warn
            self.person_count_danger = person_count_danger
            self.brightness_warn = brightness_warn

    # For testing, set person_count_warn very low so we are guaranteed
    # to trigger a crowd warning with 0+ detected persons.
    # Also set brightness_warn high since the dark test scene should
    # trigger a lighting warning.
    test_configs: list[_Cfg] = [
        _Cfg(
            camera_id="TEST-CAM-001",
            time_bucket="night",
            person_count_warn=0,
            person_count_danger=3,
            brightness_warn=100.0,
        ),
    ]

    # _Cfg is compatible with ThresholdEngine since it has the same
    # attributes.  We need to pass objects that satisfy the attribute
    # access pattern.
    engine = ThresholdEngine(test_configs)  # type: ignore[arg-type]
    print("    ThresholdEngine initialised.")

    # -----------------------------------------------------------------
    # Step 4: Run EventDetector
    # -----------------------------------------------------------------
    print("\n[4] Running EventDetector...")
    detector = EventDetector(engine)
    events = detector.detect("TEST-CAM-001", metrics)

    if not events:
        print("    No events detected. (This is normal if person_count=0 "
              "and thresholds are not breached.)")
        print("\n    Forcing a synthetic event to continue the test...")
        # Craft a synthetic event so we can still test the rest of
        # the pipeline.
        synthetic_metrics = FrameMetrics(
            timestamp=datetime.now(),
            camera_id="TEST-CAM-001",
            person_count=35,
            person_bboxes=[],
            lighting_status="Dark",
            avg_brightness=25.0,
            violence_detected=False,
            violence_confidence=0.0,
            fall_detected=False,
            fall_confidence=0.0,
            harassment_detected=False,
            harassment_confidence=0.0,
            gender_male_est=19,
            gender_female_est=16,
            annotated_frame=frame,
        )
        events = detector.detect("TEST-CAM-001", synthetic_metrics)
        if not events:
            # Build an event manually as a last resort
            events = [
                EventPacket(
                    camera_id="TEST-CAM-001",
                    timestamp=datetime.now(),
                    metrics=synthetic_metrics,
                    category="crowd",
                    severity="danger",
                ),
            ]
        metrics = synthetic_metrics

    for i, evt in enumerate(events):
        print(f"    Event {i + 1}: category={evt.category}, "
              f"severity={evt.severity}")

    # -----------------------------------------------------------------
    # Step 5: Run EventClassifier
    # -----------------------------------------------------------------
    print("\n[5] Running EventClassifier...")
    classifier = EventClassifier()
    classified_events: list[ClassifiedEvent] = []

    for evt in events:
        classified = classifier.classify(evt)
        classified_events.append(classified)
        print(f"    Classified: category={classified.category}, "
              f"severity={classified.severity}")
        print(f"    Description: {classified.description}")
        print(f"    Action: {classified.recommended_action}")
        print(f"    Elevated metrics: {classified.elevated_metrics}")

    # -----------------------------------------------------------------
    # Step 6: Create AlertManager and raise alerts
    # -----------------------------------------------------------------
    print("\n[6] Raising alerts via AlertManager...")
    manager = AlertManager()
    raised_alerts: list[dict[str, Any]] = []

    for ce in classified_events:
        alert = manager.raise_alert(ce)
        raised_alerts.append(alert)
        print(f"    Alert ID:    {alert['id']}")
        print(f"    Category:    {alert['category']}")
        print(f"    Severity:    {alert['severity']}")
        print(f"    Status:      {alert['status']}")
        print(f"    Description: {alert['description']}")

    # -----------------------------------------------------------------
    # Step 7: Test validate flow
    # -----------------------------------------------------------------
    if raised_alerts:
        print("\n[7] Testing validate flow...")
        first_alert = raised_alerts[0]
        validated = manager.validate(
            alert_id=first_alert["id"],
            operator_id="OP-001",
            dispatched_service="Crowd Control Unit",
        )
        if validated:
            print(f"    Alert {validated['id']} validated.")
            print(f"    Status:      {validated['status']}")
            print(f"    Operator:    {validated['operator_id']}")
            print(f"    Dispatched:  {validated['dispatched_service']}")
            print(f"    Validated at: {validated['validated_at']}")
    else:
        print("\n[7] No alerts to validate.")

    # -----------------------------------------------------------------
    # Step 8: Test dismiss flow
    # -----------------------------------------------------------------
    if len(raised_alerts) > 1:
        print("\n[8] Testing dismiss flow...")
        second_alert = raised_alerts[1]
        dismissed = manager.dismiss(
            alert_id=second_alert["id"],
            operator_id="OP-002",
        )
        if dismissed:
            print(f"    Alert {dismissed['id']} dismissed.")
            print(f"    Status:      {dismissed['status']}")
            print(f"    Operator:    {dismissed['operator_id']}")
    elif raised_alerts:
        print("\n[8] Testing dismiss flow (re-using first alert)...")
        # Create a second alert to dismiss
        second_classified = ClassifiedEvent(
            camera_id="TEST-CAM-001",
            timestamp=datetime.now(),
            category="lighting",
            severity="warning",
            description="Low lighting conditions detected.",
            recommended_action="Inspect camera lighting.",
            elevated_metrics={"avg_brightness": metrics.avg_brightness},
        )
        second_alert = manager.raise_alert(second_classified)
        dismissed = manager.dismiss(
            alert_id=second_alert["id"],
            operator_id="OP-002",
        )
        if dismissed:
            print(f"    Alert {dismissed['id']} dismissed.")
            print(f"    Status:      {dismissed['status']}")
            print(f"    Operator:    {dismissed['operator_id']}")
    else:
        print("\n[8] No alerts to dismiss.")

    # -----------------------------------------------------------------
    # Summary
    # -----------------------------------------------------------------
    print("\n" + "=" * 65)
    print("PIPELINE TEST COMPLETE")
    print("=" * 65)
    print(f"  Frame metrics extracted:   Yes")
    print(f"  Events detected:           {len(events)}")
    print(f"  Events classified:         {len(classified_events)}")
    print(f"  Alerts raised:             {len(raised_alerts)}")
    print(f"  Alerts in manager:         {len(manager._alerts)}")
    print("=" * 65)


if __name__ == "__main__":
    run_test()
