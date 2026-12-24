import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
load_dotenv(Path(__file__).resolve().parent / ".env")
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "False")  # Gemini API key only


@dataclass
class AgentConfig:
    # Reads model from environment GEMINI_MODEL.
    # Default: gemini-3.5-flash-lite (override with GEMINI_MODEL in .env).
    model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    max_iterations: int = 3
    pii_redaction_enabled: bool = True
    injection_detection_enabled: bool = True


config = AgentConfig()
