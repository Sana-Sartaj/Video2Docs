import pytest

from common.errors import AppError, NotFoundError, QuotaExceededError


def test_domain_errors_are_app_errors() -> None:
    assert issubclass(NotFoundError, AppError)
    assert issubclass(QuotaExceededError, AppError)


def test_domain_error_can_be_raised_and_caught() -> None:
    with pytest.raises(AppError):
        raise NotFoundError("source_item not found")
