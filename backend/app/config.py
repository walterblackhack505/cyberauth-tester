"""Application configuration.

Values come from environment variables (or a `.env` file). Hard safety limits
are module constants on purpose: they cannot be raised through the API or env.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

# ---------------------------------------------------------------------------
# Hard limits (enforced server-side, not configurable at runtime)
# ---------------------------------------------------------------------------
HARD_MAX_REQUESTS_PER_RUN = 500
HARD_MAX_ATTEMPTS_PER_CHECK = 50
HARD_MAX_TIMING_SAMPLES = 20
HARD_MAX_REQUEST_INTERVAL_MS = 2000
HARD_MAX_CONCURRENT_RUNS = 1
HARD_MAX_RUN_SECONDS = 300

# The only target the tester can ever talk to. It is never resolved over the
# network: requests go through an in-process ASGI transport (see tester.engine).
LAB_INTERNAL_BASE_URL = "http://lab.internal"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_prefix="CYBERAUTH_",
        extra="ignore",
    )

    database_url: str = Field(default=f"sqlite:///{(BACKEND_DIR / 'data' / 'cyberauth.db').as_posix()}")
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # PBKDF2 work factor for the synthetic lab accounts. Higher = clearer
    # timing signal for the response-time check.
    lab_hash_iterations: int = Field(default=250_000, ge=10_000, le=2_000_000)
    frontend_dist: str = str(PROJECT_DIR / "frontend" / "dist")
    log_level: str = "INFO"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
