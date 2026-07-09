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
