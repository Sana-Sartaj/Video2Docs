from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str | None = None
    voyage_api_key: str | None = None

    # Task→model routing table (BLUEPRINT.md §2: cheap model for drafting,
    # strong model for grounding-critical work). Routing *logic* is feature
    # work; the configuration surface is foundation.
    chat_model: str = "claude-sonnet-5"
    generation_model: str = "claude-haiku-4-5-20251001"
    verification_model: str = "claude-haiku-4-5-20251001"
    embedding_model: str = "voyage-3"
    embedding_dimensions: int = 1024  # must match chunks.embedding vector(1024)


@lru_cache
def get_settings() -> LLMSettings:
    return LLMSettings()
