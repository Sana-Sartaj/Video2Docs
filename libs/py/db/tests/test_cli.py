"""CLI argument-surface and error-path tests — no database needed."""

import pytest

from db.cli import main


def test_requires_subcommand() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main([])
    assert excinfo.value.code == 2


def test_unknown_subcommand_rejected() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["definitely-not-a-command"])
    assert excinfo.value.code == 2


def test_downgrade_requires_revision() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["downgrade"])
    assert excinfo.value.code == 2


def test_unreachable_database_exits_1_not_traceback() -> None:
    # Port 1 is never a Postgres server; the CLI must convert the connection
    # failure into a logged error + exit code 1, not an unhandled traceback.
    exit_code = main(
        [
            "--database-url",
            "postgresql+psycopg://nobody:nothing@127.0.0.1:1/nope",
            "verify",
        ]
    )
    assert exit_code == 1
