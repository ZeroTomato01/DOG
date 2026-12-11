"""Application settings, loaded from environment variables or a local .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_prefix="DOG_",
        extra="ignore",
    )

    app_name: str = "DOG Assistant API"
    version: str = "0.1.0"
    debug: bool = False

    host: str = "127.0.0.1"
    port: int = 8000

    # SQLite file for local storage (used from step 3 onwards).
    database_path: Path = BACKEND_DIR / "data" / "dog.db"

    # IANA timezone for medication times, e.g. "Europe/Amsterdam". None = system timezone.
    timezone: str | None = None

    # Medication alarm module
    alarm_enabled: bool = True
    alarm_interval_s: float = 10.0
    medication_missed_after_min: int = 30  # unanswered alarm becomes "missed" after this long

    # Nova (speech-to-text). Set DOG_NOVA_API_KEY in .env; the key never goes to the frontend.
    nova_api_key: SecretStr = SecretStr("")
    nova_base_url: str = "https://api.nova.datalabrotterdam.nl/v1"
    nova_stt_model: str = "openai/whisper-large-v3-turbo"
    nova_language: str = "nl"
    nova_tts_model: str = "drama-3"            # Dutch voices; same as the Reva prototype
    nova_tts_voice: str = "nl-female-lotte"
    nova_tts_speed: float = Field(1.0, ge=0.5, le=2.0)
    nova_chat_model: str = "glm-5.3-flash"  # any chat model from Nova's /v1/models
    # System prompt of the voice assistant. Plain text file, re-read on every request: edit it freely.
    voice_prompt_path: Path = BACKEND_DIR / "prompts" / "voice_assistant.md"
    # Short voice chat memory (in RAM): last N exchanges, character cap, forgotten after idle seconds. 0 turns = off.
    # Spoken replies are cached in RAM so repeated phrases are instant and free. Megabytes; 0 = off.
    tts_cache_mb: int = 32
    voice_history_turns: int = 3
    voice_history_chars: int = 1200
    voice_history_idle_s: float = 180.0

    # Origins allowed to call the API from a browser (React dev server / preview).
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
        ]
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
