from llm_gateway.config import LLMSettings


def test_defaults() -> None:
    settings = LLMSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.embedding_dimensions == 1024  # must match chunks.embedding vector(1024)
    assert settings.anthropic_api_key is None


def test_routing_table_has_distinct_tiers() -> None:
    settings = LLMSettings(_env_file=None)  # type: ignore[call-arg]
    # Grounded chat uses a stronger model than bulk generation — the cost
    # lever from BLUEPRINT.md Section 2 must hold in the default config.
    assert settings.chat_model != settings.generation_model
