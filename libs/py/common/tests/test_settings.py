from common.settings import BaseAppSettings


def test_base_settings_defaults() -> None:
    settings = BaseAppSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.environment == "development"
    assert settings.log_level == "info"
