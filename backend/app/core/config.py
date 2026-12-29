"""Application settings, read from the project's .env file (never committed)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    database_url: str
    secret_key: str = "change-me"
    access_token_minutes: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
