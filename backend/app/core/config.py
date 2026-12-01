from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from env vars prefixed with `HEALFLOW_` (or `backend/.env`)."""

    model_config = SettingsConfigDict(env_prefix="HEALFLOW_", env_file=".env", extra="ignore")

    sandbox_url: str = "http://localhost:5180"
    cors_origins: list[str] = ["http://localhost:3000"]
    database_url: str = "sqlite+aiosqlite:///./data/healflow.db"

    headless: bool = True
    viewport_width: int = 1280
    viewport_height: int = 800

    # CDP screencast: JPEG quality (0-100). Lower = smaller WebSocket frames.
    screencast_quality: int = 60

    # Dual-track executor
    fast_path_timeout_ms: int = 2000
    expect_timeout_ms: int = 3000
    heal_max_attempts: int = 2
    # Hold the healing highlight on screen before acting. For demo recordings only:
    # it adds to every healed step's duration, so keep it 0 for benchmarks.
    heal_highlight_pause_ms: int = 0

    # Healer LLM (Anthropic). The key is also accepted as plain ANTHROPIC_API_KEY.
    anthropic_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("HEALFLOW_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY")
    )
    healer_model: str = "claude-opus-5-5"
    # Picking one element from a short list is a simple task: low effort keeps
    # the Healing Path fast. Raise it if healing accuracy drops.
    healer_effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"


@lru_cache
def get_settings() -> Settings:
    return Settings()
