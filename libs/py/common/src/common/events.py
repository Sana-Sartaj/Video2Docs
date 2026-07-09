"""Cross-module event foundation (ARCHITECTURE.md Section 9, BLUEPRINT.md rule 9).

Defines the versioned event envelope every publisher/consumer shares, the
canonical event names, and SNS/SQS client factories. Publishing/consuming
loops belong to the owning modules; the envelope contract lives here so no
two modules invent divergent shapes.
"""

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict

# Canonical event names — the only values event_name may take. Consumers
# must treat unknown names as ignorable (forward compatibility).
SOURCE_READY = "source.ready"
SOURCE_FAILED = "source.failed"
REVIEW_DUE = "review.due"
QUOTA_WARNING = "quota.warning"
QUOTA_EXCEEDED = "quota.exceeded"
USER_CREATED = "user.created"

ALL_EVENTS = frozenset(
    {SOURCE_READY, SOURCE_FAILED, REVIEW_DUE, QUOTA_WARNING, QUOTA_EXCEEDED, USER_CREATED}
)


class EventBusSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="EVENTS_", extra="ignore")

    topic_arn: str | None = None  # SNS topic for fan-out publishing
    endpoint: str | None = None  # set for localstack in local dev
    region: str = "us-east-1"


@dataclass(frozen=True)
class EventEnvelope:
    """The wire format for every cross-module event.

    `event_id` is the idempotency key — consumers must dedupe on it
    (BLUEPRINT.md rule 15). `version` allows payload evolution without
    breaking older consumers.
    """

    event_name: str
    payload: dict[str, Any]
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    occurred_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    version: int = 1

    def __post_init__(self) -> None:
        if self.event_name not in ALL_EVENTS:
            raise ValueError(f"unknown event name: {self.event_name!r}")

    def to_json(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"), sort_keys=True)

    @classmethod
    def from_json(cls, raw: str) -> "EventEnvelope":
        data = json.loads(raw)
        return cls(
            event_name=data["event_name"],
            payload=data["payload"],
            event_id=data["event_id"],
            occurred_at=data["occurred_at"],
            version=data["version"],
        )


def make_sns_client(settings: EventBusSettings) -> Any:
    import boto3

    kwargs: dict[str, Any] = {"region_name": settings.region}
    if settings.endpoint:
        kwargs["endpoint_url"] = settings.endpoint
    return boto3.client("sns", **kwargs)


def make_sqs_client(settings: EventBusSettings) -> Any:
    import boto3

    kwargs: dict[str, Any] = {"region_name": settings.region}
    if settings.endpoint:
        kwargs["endpoint_url"] = settings.endpoint
    return boto3.client("sqs", **kwargs)


def publish_event(sns_client: Any, settings: EventBusSettings, event: EventEnvelope) -> str:
    """Publish an envelope to the fan-out topic; returns the provider message id.

    `event_name` rides as a message attribute so SQS subscriptions can
    filter server-side instead of every consumer parsing every message.
    """
    if not settings.topic_arn:
        raise ValueError("EVENTS_TOPIC_ARN is not configured")
    response = sns_client.publish(
        TopicArn=settings.topic_arn,
        Message=event.to_json(),
        MessageAttributes={"event_name": {"DataType": "String", "StringValue": event.event_name}},
    )
    return response["MessageId"]
