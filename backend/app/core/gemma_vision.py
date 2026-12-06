"""Gemma Vision integration via Google Gemini API for VIGIL-AI.

Provides AI-based classification of security camera scenes using
Google's Gemini API (gemini-2.0-flash) for visual threat detection
including fights, sexual assault, weapons, and casualties.
"""

import base64
import json
import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class ThreatType(str, Enum):
    """Classification categories for threat detection."""
    FIGHT = "FIGHT"
    SEXUAL_ASSAULT = "SEXUAL_ASSAULT"
    WEAPON = "WEAPON"
    MEDICAL_EMERGENCY = "MEDICAL_EMERGENCY"
    VIOLENCE = "VIOLENCE"
    SAFE = "SAFE"
    UNKNOWN = "UNKNOWN"


@dataclass
class GemmaClassification:
    """Result from Gemma Vision classification."""
    classification: ThreatType
    severity: str  # RED, ORANGE, YELLOW
    confidence: float
    rationale: str


# System prompt for comprehensive threat detection
GEMMA_SYSTEM_PROMPT = """You are a specialized security and threat analysis system. Analyze the provided surveillance camera image with extreme precision.

**THREAT CATEGORIES** (classify into exactly ONE):

1. **FIGHT**: Active physical combat between two or more people — punching, kicking, hitting, wrestling, or people surrounding a conflict. 
   - *CRITICAL*: Two people standing together, talking, or walking is NOT a fight. Only classify as FIGHT if there is clear aggressive physical contact.

2. **SEXUAL_ASSAULT**: Non-consensual physical contact, resistance, dragging, or overpowering with sexual intent.

3. **WEAPON**: Visible firearms, blades, or blunt objects being wielded as weapons.

4. **MEDICAL_EMERGENCY**: Person collapsed, bleeding, or being carried.

5. **VIOLENCE**: One-sided assault, dragging, or forceful intimidation.

6. **SAFE**: Normal behavior.
   - *CRITICAL*: If two people are standing or talking peacefully, it is SAFE. Do NOT use the word "CROWD" to describe two people. A "CROWD" requires at least 5 people.

7. **UNKNOWN**: Scene is unclear or blurry.

**CRITICAL RULES**:
- If a weapon is visible, classify as WEAPON.
- Distinguish FIGHT from VIOLENCE.
- **PEOPLE COUNT**: Correctly identify individuals. Two people is a "Pair", not a "Crowd".
- When uncertain, lean toward the more severe classification.

**Output Format** (return ONLY valid JSON, no markdown):
{
  "classification": "FIGHT" | "SEXUAL_ASSAULT" | "WEAPON" | "MEDICAL_EMERGENCY" | "VIOLENCE" | "SAFE" | "UNKNOWN",
  "severity": "RED" | "ORANGE" | "YELLOW",
  "confidence": 0.0-1.0,
  "rationale": "Brief description of what you see. Avoid using 'Crowd' for small numbers of people."
}"""


class GemmaVisionClient:
    """Client for Gemma Vision model inference via Google Gemini API.

    Uses the OpenAI-compatible endpoint provided by Google Gemini API
    (gemini-2.0-flash model) for fast, cost-effective vision analysis.
    """

    def __init__(
        self,
        model_name: str = "gemini-2.0-flash",
        use_api: bool = True,
        api_endpoint: Optional[str] = None,
        api_key: Optional[str] = None,
        device: str = "cpu",
    ):
        self.model_name = model_name
        self.use_api = use_api
        self.api_endpoint = api_endpoint or "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
        self.api_key = api_key
        self.device = device

        # For local inference (fallback, not recommended)
        self._model = None
        self._processor = None

        if not use_api:
            self._load_local_model()

    def _load_local_model(self) -> None:
        """Load model locally using transformers (not recommended for production)."""
        try:
            import torch
            from transformers import AutoModelForVision2Seq, AutoProcessor

            logger.info(f"Loading {self.model_name} on {self.device}...")
            self._processor = AutoProcessor.from_pretrained(self.model_name)
            self._model = AutoModelForVision2Seq.from_pretrained(
                self.model_name,
                torch_dtype=torch.float16 if self.device == "cuda" else torch.float32,
                device_map=self.device,
            )
            self._model.eval()
            logger.info("Gemma Vision model loaded successfully")
        except ImportError as e:
            logger.warning(f"Could not load transformers: {e}. Will use API mode.")
            self.use_api = True
        except Exception as e:
            logger.error(f"Failed to load Gemma model: {e}")
            self.use_api = True

    def _encode_frame(self, frame: np.ndarray) -> str:
        """Encode frame as base64 for API transmission."""
        success, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not success:
            raise ValueError("Failed to encode frame as JPEG")
        return base64.b64encode(buffer).decode('utf-8')

    def _build_prompt(
        self,
        person_count: int,
        proximity_status: str = "unknown",
    ) -> str:
        """Build the user prompt with detection context."""
        return f"""Analyze this security camera frame for threats.

**Sensor Data Context**:
- Detected Persons: {person_count}
- Proximity Status: {proximity_status}

Classify the scene and provide your assessment in the required JSON format. Remember: false negatives cost lives — when uncertain, lean toward the more severe classification."""

    def classify_frame(
        self,
        frame: np.ndarray,
        person_count: int,
        proximity_status: str = "unknown",
    ) -> GemmaClassification:
        """Classify a frame using Gemma Vision.

        Args:
            frame: BGR numpy array from OpenCV
            person_count: Number of detected persons
            proximity_status: Description of person proximity

        Returns:
            GemmaClassification with the model's assessment
        """
        prompt = self._build_prompt(person_count, proximity_status)

        if self.use_api:
            return self._classify_via_api(frame, prompt)
        else:
            return self._classify_locally(frame, prompt)

    def _classify_via_api(
        self,
        frame: np.ndarray,
        prompt: str,
    ) -> GemmaClassification:
        """Make classification request via Google Gemini API."""
        import httpx
        import time

        if not self.api_key:
            logger.warning("No Gemini API key configured. Set GEMMA_API_KEY in .env")
            return GemmaClassification(
                classification=ThreatType.UNKNOWN,
                severity="YELLOW",
                confidence=0.0,
                rationale="Gemini API key not configured. Set GEMMA_API_KEY in .env file."
            )

        # Resize image for optimal token usage and compatible resolution (Gemma-3 likes ~896x896)
        h, w = frame.shape[:2]
        max_dim = 896
        if h > max_dim or w > max_dim:
            scale = max_dim / max(h, w)
            frame = cv2.resize(frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

        image_base64 = self._encode_frame(frame)

        # Merge system prompt into user message for better compatibility with some NIM models
        combined_prompt = f"{GEMMA_SYSTEM_PROMPT}\n\nSENSOR CONTEXT AND REQUEST:\n{prompt}"

        payload = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": combined_prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_base64}"
                            }
                        }
                    ]
                }
            ],
            "max_tokens": 512,
            "temperature": 0.1,
            "stream": False
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }

        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = httpx.post(
                    self.api_endpoint,
                    json=payload,
                    headers=headers,
                    timeout=30.0,
                )
                
                if response.status_code == 429:
                    wait_time = (2 ** attempt) * 2.0
                    logger.warning(f"Gemma API (429) Rate Limit hit. Retry {attempt+1}/{max_retries} in {wait_time}s...")
                    time.sleep(wait_time)
                    continue
                    
                response.raise_for_status()
                result = response.json()

                content = result.get("choices", [{}])[0].get("message", {}).get("content", "{}")
                return self._parse_response(content)

            except Exception as e:
                logger.error(f"Gemma API attempt {attempt+1} failed: {e}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                break
        
        return GemmaClassification(
            classification=ThreatType.UNKNOWN,
            severity="YELLOW",
            confidence=0.0,
            rationale="Gemma API analysis failed after multiple attempts (Likely 429 Rate Limit or Connection issue)."
        )

    def _classify_locally(
        self,
        frame: np.ndarray,
        prompt: str,
    ) -> GemmaClassification:
        """Run classification using local model (fallback)."""
        try:
            import torch
            from PIL import Image

            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(frame_rgb)

            inputs = self._processor(
                images=pil_image,
                text=prompt,
                return_tensors="pt",
            ).to(self.device)

            with torch.no_grad():
                outputs = self._model.generate(
                    **inputs,
                    max_new_tokens=256,
                    temperature=0.1,
                    do_sample=True,
                )

            response = self._processor.decode(outputs[0], skip_special_tokens=True)
            return self._parse_response(response)

        except Exception as e:
            logger.error(f"Local inference failed: {e}")
            return GemmaClassification(
                classification=ThreatType.UNKNOWN,
                severity="YELLOW",
                confidence=0.0,
                rationale=f"Local inference error: {str(e)}"
            )

    def _parse_response(self, content: str) -> GemmaClassification:
        """Parse model response into GemmaClassification."""
        try:
            # Extract JSON from response (may have markdown formatting)
            json_start = content.find('{')
            json_end = content.rfind('}') + 1
            if json_start >= 0 and json_end > json_start:
                json_str = content[json_start:json_end]
                data = json.loads(json_str)

                classification_str = data.get("classification", "UNKNOWN").upper()
                try:
                    classification = ThreatType(classification_str)
                except ValueError:
                    classification = ThreatType.UNKNOWN

                severity = data.get("severity", "YELLOW").upper()
                if severity not in ("RED", "ORANGE", "YELLOW"):
                    severity = "YELLOW"

                confidence = float(data.get("confidence", 0.5))
                confidence = max(0.0, min(1.0, confidence))

                rationale = data.get("rationale", "No rationale provided")

                return GemmaClassification(
                    classification=classification,
                    severity=severity,
                    confidence=confidence,
                    rationale=rationale,
                )

        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"Failed to parse Gemma response: {e}")

        return GemmaClassification(
            classification=ThreatType.UNKNOWN,
            severity="YELLOW",
            confidence=0.0,
            rationale="Failed to parse model response"
        )


# Convenience function for quick classification
def classify_interaction(
    frame: np.ndarray,
    person_count: int,
    proximity_status: str = "unknown",
    client: Optional[GemmaVisionClient] = None,
) -> GemmaClassification:
    """Classify interaction in a frame using Gemma Vision."""
    if client is None:
        client = GemmaVisionClient()
    return client.classify_frame(frame, person_count, proximity_status)
