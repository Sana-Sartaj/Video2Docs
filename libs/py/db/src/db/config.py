from functools import lru_cache

from common.settings import BaseAppSettings


class MigrationSettings(BaseAppSettings):
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/app"


@lru_cache
def get_settings() -> MigrationSettings:
    return MigrationSettings()
