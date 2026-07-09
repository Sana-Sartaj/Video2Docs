import pytest

from common.events import (
    SOURCE_READY,
    EventBusSettings,
    EventEnvelope,
    publish_event,
)


def test_envelope_round_trip() -> None:
    event = EventEnvelope(event_name=SOURCE_READY, payload={"source_item_id": "abc"})
    restored = EventEnvelope.from_json(event.to_json())
    assert restored == event


def test_unknown_event_name_rejected() -> None:
    with pytest.raises(ValueError, match="unknown event name"):
        EventEnvelope(event_name="not.a.real.event", payload={})


def test_event_ids_are_unique() -> None:
    first = EventEnvelope(event_name=SOURCE_READY, payload={})
    second = EventEnvelope(event_name=SOURCE_READY, payload={})
    assert first.event_id != second.event_id


def test_publish_requires_configured_topic() -> None:
    settings = EventBusSettings(_env_file=None)  # type: ignore[call-arg]
    event = EventEnvelope(event_name=SOURCE_READY, payload={})
    with pytest.raises(ValueError, match="EVENTS_TOPIC_ARN"):
        publish_event(sns_client=object(), settings=settings, event=event)


class _FakeSns:
    def __init__(self) -> None:
        self.published: list[dict] = []

    def publish(self, **kwargs: object) -> dict:
        self.published.append(kwargs)
        return {"MessageId": "msg-1"}


def test_publish_sends_envelope_with_filterable_attribute() -> None:
    settings = EventBusSettings(_env_file=None, topic_arn="arn:aws:sns:us-east-1:0:t")  # type: ignore[call-arg]
    fake = _FakeSns()
    event = EventEnvelope(event_name=SOURCE_READY, payload={"source_item_id": "abc"})

    message_id = publish_event(fake, settings, event)

    assert message_id == "msg-1"
    sent = fake.published[0]
    assert sent["TopicArn"] == settings.topic_arn
    assert sent["MessageAttributes"]["event_name"]["StringValue"] == SOURCE_READY
    assert EventEnvelope.from_json(sent["Message"]) == event
