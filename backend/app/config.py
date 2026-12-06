from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "SV-AGEIS"
    DATABASE_URL: str = "sqlite:///./alerts.db"
    MODEL_PATH: str = "models/new/best.pt"
    PROCESSING_FPS: int = 5
    TEMPORAL_WINDOW_SIZE: int = 5
    TEMPORAL_TRIGGER_COUNT: int = 3
    HISTORY_DAYS: int = 7

    # Lower thresholds for PC camera / small area monitoring
    DEFAULT_PERSON_COUNT_WARN: int = 3
    DEFAULT_PERSON_COUNT_DANGER: int = 6
    DEFAULT_BRIGHTNESS_WARN: float = 80.0
    # Legacy settings accepted for existing environment files.
    FIRE_MODEL_PATH: str = "models/weights/fire.pt"
    FIRE_MODEL_IMAGE_SIZE: int = Field(800, ge=320, multiple_of=32)
    FIRE_DETECTION_CONFIDENCE: float = Field(0.30, gt=0, le=1)
    FIRE_CROP_CONFIDENCE: float = Field(0.50, gt=0, le=1)
    SMOKE_DETECTION_CONFIDENCE: float = Field(0.50, gt=0, le=1)
    DEFAULT_FIRE_CONFIDENCE_WARN: float = Field(0.65, ge=0, le=1)
    DEFAULT_VIOLENCE_THRESHOLD: float = 0.82
    DEFAULT_FALL_THRESHOLD: float = 0.50

    # Face detection & recognition settings
    KNOWN_FACES_DIR: str = "known_faces"
    UPLOADED_VIDEOS_DIR: str = "uploaded_videos"
    FACE_DETECTION_MODEL: str = "models/face/face_detection_yunet_2023mar.onnx"
    FACE_RECOGNITION_MODEL: str = "models/face/face_recognition_sface_2021dec.onnx"
    FACE_MATCH_THRESHOLD: float = 0.38

    # Gemma Vision settings - Google Gemini API
    GEMMA_USE_API: bool = True
    GEMMA_API_ENDPOINT: str = "https://integrate.api.nvidia.com/v1/chat/completions"
    GEMMA_API_KEY: str = ""
    GEMMA_MODEL_NAME: str = "google/gemma-3-27b-it"
    GEMMA_DEVICE: str = "cpu"

    # Alert cooldown: seconds between same-category alerts for same camera
    ALERT_COOLDOWN_SECONDS: int = 5

    # Auto-register PC camera on startup
    AUTO_START_PC_CAMERA: bool = False

    class Config:
        env_file = ".env"


settings = Settings()
