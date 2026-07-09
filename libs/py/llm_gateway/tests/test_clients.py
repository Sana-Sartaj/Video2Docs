import pytest

from llm_gateway.clients import (
    MissingApiKeyError,
    make_anthropic_client,
    make_async_anthropic_client,
    make_voyage_client,
)
from llm_gateway.config import LLMSettings


def _settings(**overrides: str) -> LLMSettings:
    return LLMSettings(_env_file=None, **overrides)  # type: ignore[call-arg]


def test_missing_keys_fail_at_construction() -> None:
    settings = _settings()
    with pytest.raises(MissingApiKeyError, match="ANTHROPIC_API_KEY"):
        make_anthropic_client(settings)
    with pytest.raises(MissingApiKeyError, match="ANTHROPIC_API_KEY"):
        make_async_anthropic_client(settings)
    with pytest.raises(MissingApiKeyError, match="VOYAGE_API_KEY"):
        make_voyage_client(settings)


def test_clients_construct_with_keys() -> None:
    settings = _settings(anthropic_api_key="test-key", voyage_api_key="test-key")
    assert make_anthropic_client(settings).api_key == "test-key"
    assert make_async_anthropic_client(settings).api_key == "test-key"
    assert make_voyage_client(settings) is not None
