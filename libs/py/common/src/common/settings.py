from pydantic_settings import BaseSettings, SettingsConfigDict


class BaseAppSettings(BaseSettings):
    """Base settings every service's Settings class should extend.

    Service-specific settings (database URLs, provider keys, ports) belong on
    the subclass in that service's own config.py — this base only holds the
    fields every service needs regardless of what it does.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    log_level: str = "info"
