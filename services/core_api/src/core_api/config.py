from functools import lru_cache

from common.settings import BaseAppSettings


class Settings(BaseAppSettings):
    port: int = 8000
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/app"
    redis_url: str = "redis://localhost:6379/0"
    temporal_address: str = "localhost:7233"


@lru_cache
def get_settings() -> Settings:
    return Settings()
