from typing import Annotated
from uuid import UUID, uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from core_api.auth import AuthContext, get_auth_context
from core_api.config import Settings, get_settings

TOKEN = "test-internal-token"


@pytest.fixture
def client() -> TestClient:
    """A minimal app with one protected route — routes are test-only; the
    dependency under test is the real one."""
    app = FastAPI()

    @app.get("/protected")
    def protected(auth: Annotated[AuthContext, Depends(get_auth_context)]) -> dict[str, str]:
        return {"user_id": str(auth.user_id)}

    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,  # type: ignore[call-arg]
        internal_api_token=TOKEN,
    )
    return TestClient(app)


def test_valid_token_and_user_id(client: TestClient) -> None:
    user_id = uuid4()
    response = client.get(
        "/protected",
        headers={"X-Internal-Token": TOKEN, "X-User-Id": str(user_id)},
    )
    assert response.status_code == 200
    assert UUID(response.json()["user_id"]) == user_id


def test_missing_token_rejected(client: TestClient) -> None:
    response = client.get("/protected", headers={"X-User-Id": str(uuid4())})
    assert response.status_code == 401


def test_wrong_token_rejected(client: TestClient) -> None:
    response = client.get(
        "/protected",
        headers={"X-Internal-Token": "wrong", "X-User-Id": str(uuid4())},
    )
    assert response.status_code == 401


def test_missing_user_id_rejected(client: TestClient) -> None:
    response = client.get("/protected", headers={"X-Internal-Token": TOKEN})
    assert response.status_code == 401


def test_malformed_user_id_rejected(client: TestClient) -> None:
    response = client.get(
        "/protected",
        headers={"X-Internal-Token": TOKEN, "X-User-Id": "not-a-uuid"},
    )
    assert response.status_code == 401


def test_unconfigured_auth_fails_closed() -> None:
    app = FastAPI()

    @app.get("/protected")
    def protected(auth: Annotated[AuthContext, Depends(get_auth_context)]) -> dict[str, str]:
        return {"user_id": str(auth.user_id)}

    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,  # type: ignore[call-arg]
        internal_api_token=None,
    )
    client = TestClient(app)
    response = client.get(
        "/protected",
        headers={"X-Internal-Token": "anything", "X-User-Id": str(uuid4())},
    )
    assert response.status_code == 503
