from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables (case-insensitive)."""

    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql://rag:rag@localhost:5432/rag"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:1b"
    # Shared secret that the Next.js server sends as "Authorization: Bearer <token>".
    # Empty means "not configured": protected endpoints refuse every request.
    ai_service_token: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
