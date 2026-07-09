from common.storage import StorageSettings, make_s3_client


def test_settings_defaults() -> None:
    settings = StorageSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.region == "us-east-1"
    assert settings.endpoint is None


def test_client_construction_with_explicit_credentials() -> None:
    settings = StorageSettings(
        _env_file=None,  # type: ignore[call-arg]
        endpoint="http://localhost:9000",
        access_key_id="test",
        secret_access_key="test",
    )
    client = make_s3_client(settings)
    assert client.meta.endpoint_url == "http://localhost:9000"
    assert client.meta.region_name == "us-east-1"
