"""S3/R2 object-storage client foundation (ARCHITECTURE.md Section 5).

Factory + typed settings only — bucket/key conventions and upload/purge
logic belong to the modules that own them (ingestion intake, export).
"""

from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict


class StorageSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="S3_", extra="ignore")

    endpoint: str | None = None  # None = real AWS S3; set for R2/MinIO/localstack
    bucket: str = "ai-learning-companion-dev"
    access_key_id: str | None = None
    secret_access_key: str | None = None
    region: str = "us-east-1"


def make_s3_client(settings: StorageSettings) -> Any:
    """Build a configured boto3 S3 client.

    Credentials fall back to the standard AWS chain (env, profile, IAM role)
    when not set explicitly — explicit keys are for local dev against
    MinIO/localstack, not production.
    """
    import boto3

    kwargs: dict[str, Any] = {"region_name": settings.region}
    if settings.endpoint:
        kwargs["endpoint_url"] = settings.endpoint
    if settings.access_key_id and settings.secret_access_key:
        kwargs["aws_access_key_id"] = settings.access_key_id
        kwargs["aws_secret_access_key"] = settings.secret_access_key
    return boto3.client("s3", **kwargs)
