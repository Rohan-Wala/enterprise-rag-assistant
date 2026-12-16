from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables (case-insensitive)."""

    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql://rag:rag@localhost:5432/rag"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:1b"
    # Context window in tokens. Larger values cost RAM and make CPU prompt processing slower.
    ollama_num_ctx: int = 2048
    # Seconds to wait for each chunk from Ollama. The first chunk includes model loading.
    ollama_request_timeout: float = 120.0
    # Character budget for conversation history sent to the model (about 4 chars per token).
    chat_max_input_chars: int = 6000
    chat_default_max_tokens: int = 512

    # --- documents (Phase 2) ---
    # Original uploads live here, under <org_id>/<document_id>. Never under the user's filename.
    storage_dir: str = "./storage"
    max_upload_mb: int = 20
    max_pdf_pages: int = 500
    max_extracted_chars: int = 5_000_000
    # Shared secret that the Next.js server sends as "Authorization: Bearer <token>".
    # Empty means "not configured": protected endpoints refuse every request.
    ai_service_token: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
