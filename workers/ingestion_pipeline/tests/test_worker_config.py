from ingestion_pipeline.config import Settings


def test_settings_defaults() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.task_queue == "ingestion-pipeline"
    assert settings.temporal_address == "localhost:7233"
