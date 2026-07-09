from functools import lru_cache

from common.settings import BaseAppSettings


class Settings(BaseAppSettings):
    port: int = 8000
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/app"
    redis_url: str = "redis://localhost:6379/0"
    temporal_address: str = "localhost:7233"
    # Shared secret the BFF sends as X-Internal-Token (see core_api/auth.py).
    # No default: auth fails closed (503) until it is explicitly configured.
    internal_api_token: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
