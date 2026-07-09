"""Fixtures for the db package.

Integration tests (marked `integration`) spin up a real Postgres 16 +
pgvector container via testcontainers and are skipped automatically when no
Docker daemon is reachable — CI runs them; a laptop without Docker still
gets the full unit layer.
"""

from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine


def _docker_available() -> bool:
    try:
        import docker

        docker.from_env().ping()
        return True
    except Exception:
        return False


DOCKER_AVAILABLE = _docker_available()

requires_docker = pytest.mark.skipif(
    not DOCKER_AVAILABLE, reason="Docker daemon not available for testcontainers"
)


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    if not DOCKER_AVAILABLE:
        pytest.skip("Docker daemon not available for testcontainers")
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("pgvector/pgvector:pg16", driver="psycopg") as container:
        yield container.get_connection_url()


@pytest.fixture(scope="session")
def migrated_engine(postgres_url: str) -> Iterator[Engine]:
    """A session-scoped engine against a fully migrated database."""
    from db.migrate import upgrade

    upgrade(postgres_url)
    engine = create_engine(postgres_url)
    yield engine
    engine.dispose()


@pytest.fixture
def seed_graph():
    """Callable that seeds the minimal entity graph (plan -> user ->
    workspace -> source item) constraint tests hang their rows off.

    Shared here so the two constraint-test modules don't each maintain a
    copy of the same setup SQL.
    """
    from sqlalchemy import text

    def _seed(conn) -> dict[str, str]:
        conn.execute(
            text(
                "INSERT INTO plans (id, code, name) VALUES (1, 'free', 'Free') "
                "ON CONFLICT (id) DO NOTHING"
            )
        )
        user_id = conn.execute(
            text(
                "INSERT INTO users (auth_provider_id, email) "
                "VALUES (gen_random_uuid()::text, gen_random_uuid() || '@example.com') "
                "RETURNING id"
            )
        ).scalar_one()
        workspace_id = conn.execute(
            text("INSERT INTO workspaces (owner_id) VALUES (:uid) RETURNING id"),
            {"uid": user_id},
        ).scalar_one()
        source_id = conn.execute(
            text(
                "INSERT INTO source_items (workspace_id, source_type, title, external_url) "
                "VALUES (:wid, 'youtube', 't', 'https://youtu.be/x') RETURNING id"
            ),
            {"wid": workspace_id},
        ).scalar_one()
        return {
            "user_id": str(user_id),
            "workspace_id": str(workspace_id),
            "source_id": str(source_id),
        }

    return _seed
