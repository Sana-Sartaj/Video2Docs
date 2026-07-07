from functools import lru_cache

from common.settings import BaseAppSettings


class Settings(BaseAppSettings):
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/app"
    temporal_address: str = "localhost:7233"
    task_queue: str = "ingestion-pipeline"


@lru_cache
def get_settings() -> Settings:
    return Settings()
