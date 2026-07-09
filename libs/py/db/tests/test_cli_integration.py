"""Integration test: the db-tools CLI end-to-end against a real database.

Exercises the exact command sequence a deploy pipeline runs
(migrate -> seed -> verify -> current), plus the Alembic-misuse error path.
"""

import pytest

from db.cli import main

pytestmark = pytest.mark.integration


def test_deploy_sequence_succeeds(postgres_url: str) -> None:
    assert main(["--database-url", postgres_url, "migrate"]) == 0
    assert main(["--database-url", postgres_url, "seed"]) == 0
    assert main(["--database-url", postgres_url, "verify"]) == 0
    assert main(["--database-url", postgres_url, "current"]) == 0


def test_unknown_revision_exits_1_not_traceback(postgres_url: str) -> None:
    assert main(["--database-url", postgres_url, "downgrade", "--revision", "bogus"]) == 1
