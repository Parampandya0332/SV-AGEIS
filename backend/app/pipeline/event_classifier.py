"""Hybrid event classifier using both rule-based logic and Gemma Vision.

Maps elevated metrics from an EventPacket to a concrete event
category (FIGHT, SEXUAL_ASSAULT, WEAPON, VIOLENCE, etc.)
and assigns a severity level (YELLOW, ORANGE, RED). Uses Gemma Vision
via Google Gemini API for comprehensive threat classification.
"""

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

import numpy as np

from app.config import settings
from app.pipeline.event_detector import EventPacket
from app.core.gemma_vision import ThreatType

logger = logging.getLogger(__name__)


class EventCategory(str, Enum):
    CROWD_SURGE = "crowd_surge"
    DARK_AREA_INTRUSION = "dark_area_intrusion"
    UNUSUAL_ACTIVITY = "unusual_activity"
    RIOT = "riot"
    MEDICAL_EMERGENCY = "medical_emergency"
    FIGHT = "fight"
    SEXUAL_ASSAULT = "sexual_assault"
    WEAPON_DETECTED = "weapon_detected"
    VIOLENCE = "violence"
    FRIENDLY = "friendly"


class Severity(str, Enum):
    YELLOW = "yellow"
    ORANGE = "orange"
    RED = "red"


# Routing map: category -> emergency service
SERVICE_ROUTING: dict[EventCategory, str] = {
    EventCategory.CROWD_SURGE: "Police + Medical",
    EventCategory.DARK_AREA_INTRUSION: "Police Patrol",
    EventCategory.RIOT: "Police Riot Control",
    EventCategory.MEDICAL_EMERGENCY: "Ambulance",
    EventCategory.UNUSUAL_ACTIVITY: "Police Patrol",
    EventCategory.FIGHT: "Police + Medical",
    EventCategory.SEXUAL_ASSAULT: "Police + Medical + Women Helpline",
    EventCategory.WEAPON_DETECTED: "Police Armed Response",
    EventCategory.VIOLENCE: "Police + Medical",
    EventCategory.FRIENDLY: "Monitor Only",
}

# Category descriptions for alerts
CATEGORY_DESCRIPTIONS: dict[EventCategory, str] = {
    EventCategory.FIGHT: "Physical fight detected",
    EventCategory.SEXUAL_ASSAULT: "Sexual assault detected",
    EventCategory.WEAPON_DETECTED: "Weapon detected",
    EventCategory.VIOLENCE: "Violent attack detected",
    EventCategory.MEDICAL_EMERGENCY: "Medical emergency detected",
    EventCategory.CROWD_SURGE: "Dangerous crowd density",
    EventCategory.DARK_AREA_INTRUSION: "Intrusion in poorly lit area",
    EventCategory.RIOT: "Riot situation detected",
    EventCategory.UNUSUAL_ACTIVITY: "Unusual activity detected",
    EventCategory.FRIENDLY: "Normal activity observed",
}

# Default recommended actions
CATEGORY_ACTIONS: dict[EventCategory, str] = {
    EventCategory.FIGHT: "Dispatch police and medical. Monitor for escalation.",
    EventCategory.SEXUAL_ASSAULT: "Dispatch police and medical immediately. Secure the victim. Contact women helpline.",
    EventCategory.WEAPON_DETECTED: "Dispatch armed police response immediately. Lock down area.",
    EventCategory.VIOLENCE: "Dispatch police and medical. Separate individuals if safe.",
    EventCategory.MEDICAL_EMERGENCY: "Dispatch ambulance immediately. Provide first aid guidance.",
    EventCategory.CROWD_SURGE: "Dispatch crowd-control team. Prepare medical standby.",
    EventCategory.DARK_AREA_INTRUSION: "Alert police patrol. Increase area surveillance.",
    EventCategory.RIOT: "Deploy riot control units. Establish perimeter.",
    EventCategory.UNUSUAL_ACTIVITY: "Increase monitoring. Alert patrol if situation escalates.",
    EventCategory.FRIENDLY: "Continue monitoring. No immediate action required.",
}


@dataclass
class ClassifiedEvent:
    """An event enriched with category, severity, and routing info."""

    event_packet: EventPacket
    category: EventCategory
    severity: Severity
    description: str
    recommended_action: str
    dispatched_service: str
    gemma_confidence: Optional[float] = None
    gemma_rationale: Optional[str] = None


class EventClassifier:
    """Hybrid classifier using rules + Gemma Vision.

    Rules are evaluated in priority order. For person
    interactions, Gemma Vision differentiates between threats:
    FIGHT, SEXUAL_ASSAULT, WEAPON, VIOLENCE, MEDICAL_EMERGENCY.
    """

    def __init__(
        self,
        use_gemma: bool = True,
        gemma_client=None,
    ) -> None:
        self.use_gemma = use_gemma
        self._gemma_client = gemma_client
        self._gemma_initialized = False
        # Track last Gemma analysis time per camera to limit API calls
        self._last_gemma_analysis: dict[str, float] = {}
        # Minimum seconds between Gemma API calls per camera
        # Increased to 10s to stay within OpenRouter free tier limits (avg 6-20 RPM)
        self._gemma_interval: float = 10.0

    def _get_gemma_client(self):
        """Lazy-load Gemma client on first use."""
        if self._gemma_initialized:
            return self._gemma_client

        self._gemma_initialized = True

        if self._gemma_client is not None:
            return self._gemma_client

        if not self.use_gemma:
            return None

        try:
            from app.core.gemma_vision import GemmaVisionClient

            self._gemma_client = GemmaVisionClient(
                model_name=settings.GEMMA_MODEL_NAME,
                use_api=settings.GEMMA_USE_API,
                api_endpoint=settings.GEMMA_API_ENDPOINT if settings.GEMMA_USE_API else None,
                api_key=settings.GEMMA_API_KEY if settings.GEMMA_USE_API else None,
                device=settings.GEMMA_DEVICE,
            )
            logger.info("Gemma Vision client initialized (model: %s, API: %s)",
                       settings.GEMMA_MODEL_NAME, settings.GEMMA_USE_API)
        except Exception as e:
            logger.warning(f"Failed to initialize Gemma client: {e}. Using rule-based only.")
            self._gemma_client = None

        return self._gemma_client

    def _should_run_gemma(self, camera_id: str) -> bool:
        """Check if enough time has passed since last Gemma analysis for this camera."""
        import time
        last = self._last_gemma_analysis.get(camera_id, 0)
        if time.time() - last >= self._gemma_interval:
            return True
        return False

    def classify(
        self,
        event_packet: EventPacket,
        frame: Optional[np.ndarray] = None,
        person_count: int = 0,
        proximity_status: str = "unknown",
    ) -> ClassifiedEvent:
        """Classify an EventPacket into a ClassifiedEvent."""
        em = event_packet.elevated_metrics
        keys = set(em.keys())
        camera_id = event_packet.camera_id

        # --- Violence rules (High Priority) ---
        if "violence" in keys:
            # Trust YOLO model detection directly — no secondary verification.
            # Gemma is NOT used for live detection; alerts fire immediately on model output.
            return self._build(
                event_packet,
                EventCategory.VIOLENCE,
                Severity.RED,
                "Physical violence detected by on-device model.",
                CATEGORY_ACTIONS[EventCategory.VIOLENCE],
            )

        # --- Sexual Harassment rules ---
        if "harassment" in keys:
            h_data = em["harassment"]
            
            # For "danger" level, use Gemma Vision to confirm intent/struggle if enabled
            if h_data["level"] == "danger" and self.use_gemma:
                if self._should_run_gemma(camera_id):
                    pc = em.get("person_count", {}).get("value", 2)
                    # Use a dummy frame if the packet doesn't have one (though it should in live runs)
                    frame = getattr(event_packet.event_packet, "frame", None) if hasattr(event_packet, "event_packet") else None
                    g_res = self._classify_with_gemma(
                        frame,
                        int(pc),
                        "Sustained suspicious physical proximity detected",
                        camera_id
                    )
                    if g_res:
                        return self._map_gemma_result(event_packet, g_res)

            if h_data["level"] == "danger":
                return self._build(
                    event_packet,
                    EventCategory.SEXUAL_ASSAULT,
                    Severity.RED,
                    "Suspicious sustained physical proximity detected. Potential harassment/assault.",
                    CATEGORY_ACTIONS[EventCategory.SEXUAL_ASSAULT],
                )
            return self._build(
                event_packet,
                EventCategory.SEXUAL_ASSAULT,
                Severity.ORANGE,
                "Close physical proximity between individuals detected. Monitoring required.",
                "Increase surveillance. Monitor for physical struggle or distress.",
            )

        # --- Fall rules (Critical Medical) ---
        if "fall" in keys:
            return self._build(
                event_packet,
                EventCategory.MEDICAL_EMERGENCY,
                Severity.RED,
                "Person fall detected. Potential serious medical emergency.",
                CATEGORY_ACTIONS[EventCategory.MEDICAL_EMERGENCY],
            )

        # --- Crowd + dark = intrusion ---
        if "person_count" in keys and "lighting" in keys:
            pc_data = em["person_count"]
            if pc_data["level"] == "danger":
                return self._build(
                    event_packet,
                    EventCategory.DARK_AREA_INTRUSION,
                    Severity.ORANGE,
                    "Dangerous crowd density in poorly lit area. "
                    "Potential security threat.",
                    "Alert police patrol. Increase area surveillance.",
                )
            return self._build(
                event_packet,
                EventCategory.DARK_AREA_INTRUSION,
                Severity.YELLOW,
                "Unusual crowd in poorly lit area. Monitor closely.",
                "Increase monitoring. Alert patrol if situation escalates.",
            )

        # --- Person count only - Use Gemma Vision for threat classification ---
        if "person_count" in keys:
            pc_data = em["person_count"]

            # [Gemma automatic verification disabled as per user request]
            # Manual analysis available on alert detail page.

            # Fallback to rule-based crowd classification
            if pc_data["level"] == "danger":
                exceeded_by = pc_data.get("exceeded_by", 0)
                sev = Severity.RED if exceeded_by > 10 else Severity.ORANGE
                return self._build(
                    event_packet,
                    EventCategory.CROWD_SURGE,
                    sev,
                    "Dangerous crowd density detected. "
                    "Risk of stampede or riot.",
                    "Dispatch crowd-control team. Prepare medical standby.",
                )
            if pc_data["level"] == "warning":
                return self._build(
                    event_packet,
                    EventCategory.UNUSUAL_ACTIVITY,
                    Severity.YELLOW,
                    "Elevated person count detected. Unusual activity possible.",
                    "Monitor closely. Prepare crowd-control resources.",
                )

        # --- Lighting only ---
        if "lighting" in keys:
            return self._build(
                event_packet,
                EventCategory.UNUSUAL_ACTIVITY,
                Severity.YELLOW,
                "Low lighting conditions. Surveillance quality degraded.",
                "Inspect area lighting. Consider auxiliary illumination.",
            )

        # --- Default ---
        return self._build(
            event_packet,
            EventCategory.UNUSUAL_ACTIVITY,
            Severity.YELLOW,
            "Anomalous metric combination detected.",
            "Monitor closely.",
        )

    def _map_gemma_result(
        self,
        event_packet: EventPacket,
        gemma_result,
    ) -> ClassifiedEvent:
        """Map Gemma Vision classification to our event system."""
        from app.core.gemma_vision import ThreatType

        classification = gemma_result.classification
        confidence = gemma_result.confidence
        rationale = gemma_result.rationale

        # Map Gemma severity to our severity
        gemma_sev = gemma_result.severity
        sev = Severity.RED if gemma_sev == "RED" else (
            Severity.ORANGE if gemma_sev == "ORANGE" else Severity.YELLOW
        )

        # Map classification to event category
        category_map = {
            ThreatType.FIGHT: EventCategory.FIGHT,
            ThreatType.SEXUAL_ASSAULT: EventCategory.SEXUAL_ASSAULT,
            ThreatType.WEAPON: EventCategory.WEAPON_DETECTED,
            ThreatType.MEDICAL_EMERGENCY: EventCategory.MEDICAL_EMERGENCY,
            ThreatType.VIOLENCE: EventCategory.VIOLENCE,
        }

        if classification in category_map:
            category = category_map[classification]

            # Override severity for critical categories
            if category == EventCategory.SEXUAL_ASSAULT:
                sev = Severity.RED
            elif category == EventCategory.WEAPON_DETECTED:
                sev = Severity.RED

            description = f"{CATEGORY_DESCRIPTIONS.get(category, 'Threat detected')}: {rationale}"
            action = CATEGORY_ACTIONS.get(category, "Dispatch emergency services immediately.")

            return self._build(
                event_packet,
                category,
                sev,
                description,
                action,
                gemma_confidence=confidence,
                gemma_rationale=rationale,
            )

        elif classification == ThreatType.SAFE:
            return self._build(
                event_packet,
                EventCategory.FRIENDLY,
                Severity.YELLOW,
                f"Friendly/normal activity: {rationale}",
                "Continue monitoring. No immediate action required.",
                gemma_confidence=confidence,
                gemma_rationale=rationale,
            )

        # UNKNOWN - fallback to rule-based
        return self._build(
            event_packet,
            EventCategory.UNUSUAL_ACTIVITY,
            Severity.YELLOW,
            f"Uncertain classification: {rationale}",
            "Monitor closely. Manual review recommended.",
            gemma_confidence=confidence,
            gemma_rationale=rationale,
        )

    def _classify_with_gemma(
        self,
        frame: np.ndarray,
        person_count: int,
        proximity_status: str,
        camera_id: str,
    ):
        """Use Gemma Vision to classify the scene."""
        import time

        client = self._get_gemma_client()
        if client is None:
            return None

        try:
            result = client.classify_frame(frame, person_count, proximity_status)
            # Record analysis time
            self._last_gemma_analysis[camera_id] = time.time()
            return result
        except Exception as e:
            logger.error(f"Gemma classification failed: {e}")
            from app.core.gemma_vision import GemmaClassification, ThreatType
            return GemmaClassification(
                classification=ThreatType.UNKNOWN,
                severity="YELLOW",
                confidence=0.0,
                rationale=f"Internal classification error: {str(e)}"
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build(
        event_packet: EventPacket,
        category: EventCategory,
        severity: Severity,
        description: str,
        recommended_action: str,
        gemma_confidence: Optional[float] = None,
        gemma_rationale: Optional[str] = None,
    ) -> ClassifiedEvent:
        service = SERVICE_ROUTING.get(category, "Police Patrol")
        return ClassifiedEvent(
            event_packet=event_packet,
            category=category,
            severity=severity,
            description=description,
            recommended_action=recommended_action,
            dispatched_service=service,
            gemma_confidence=gemma_confidence,
            gemma_rationale=gemma_rationale,
        )
