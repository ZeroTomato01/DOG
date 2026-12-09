"""Application settings, loaded from environment variables or a local .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field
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
