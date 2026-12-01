from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from env vars prefixed with `HEALFLOW_` (or `backend/.env`)."""

    model_config = SettingsConfigDict(env_prefix="HEALFLOW_", env_file=".env", extra="ignore")

    sandbox_url: str = "http://localhost:5180"
    cors_origins: list[str] = ["http://localhost:3000"]

    headless: bool = True
    viewport_width: int = 1280
    viewport_height: int = 800

    # CDP screencast: JPEG quality (0-100). Lower = smaller WebSocket frames.
    screencast_quality: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
