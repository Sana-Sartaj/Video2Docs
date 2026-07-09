"""`db-tools` — the Database Schema & Migration Module's operational CLI.

Usage (local dev and CI/CD):
    db-tools migrate            # upgrade to head
    db-tools migrate --revision 0003
    db-tools downgrade --revision base
    db-tools current            # show applied revision
    db-tools seed               # idempotent seed data (plans)
    db-tools verify             # schema contract check; exit 1 on drift
"""

import argparse
import sys

from alembic.util.exc import CommandError
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from common.logging import configure_logging, get_logger
from db.config import get_settings
from db.migrate import current, downgrade, upgrade
from db.seed import seed_plans
from db.session import make_session_factory, session_scope
from db.verify import verify_schema

logger = get_logger(__name__)


def _run_migrate(args: argparse.Namespace) -> int:
    upgrade(args.database_url, args.revision)
    return 0


def _run_downgrade(args: argparse.Namespace) -> int:
    downgrade(args.database_url, args.revision)
    return 0


def _run_current(args: argparse.Namespace) -> int:
    current(args.database_url)
    return 0


def _run_seed(args: argparse.Namespace) -> int:
    factory = make_session_factory(args.database_url)
    with session_scope(factory) as session:
        seed_plans(session)
    return 0


def _run_verify(args: argparse.Namespace) -> int:
    engine = create_engine(args.database_url)
    try:
        report = verify_schema(engine)
    finally:
        engine.dispose()
    if report.ok:
        logger.info("db.verify.ok")
        return 0
    for problem in report.problems():
        logger.error("db.verify.problem", detail=problem)
    return 1


def build_parser(default_database_url: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="db-tools", description=__doc__)
    parser.add_argument(
        "--database-url",
        default=default_database_url,
        help="Overrides DATABASE_URL / the configured default.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    migrate_parser = subparsers.add_parser("migrate", help="Upgrade schema")
    migrate_parser.add_argument("--revision", default="head")
    migrate_parser.set_defaults(handler=_run_migrate)

    downgrade_parser = subparsers.add_parser("downgrade", help="Downgrade schema")
    downgrade_parser.add_argument("--revision", required=True)
    downgrade_parser.set_defaults(handler=_run_downgrade)

    subparsers.add_parser("current", help="Show current revision").set_defaults(
        handler=_run_current
    )
    subparsers.add_parser("seed", help="Upsert seed data (idempotent)").set_defaults(
        handler=_run_seed
    )
    subparsers.add_parser("verify", help="Verify live schema against the contract").set_defaults(
        handler=_run_verify
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    configure_logging(settings.log_level)

    args = build_parser(settings.database_url).parse_args(argv)

    try:
        return int(args.handler(args))
    except SQLAlchemyError as exc:
        # Connection refused, bad credentials, SQL failure mid-migration, …
        # A failed migration must end in a clear, non-zero exit — never a
        # raw traceback in a deploy log ("failures are surfaced, never
        # swallowed", BLUEPRINT.md rule 11).
        logger.error("db.cli.database_error", command=args.command, error=str(exc))
        return 1
    except CommandError as exc:
        # Alembic-level misuse: unknown revision id, downgrade past base, …
        logger.error("db.cli.alembic_error", command=args.command, error=str(exc))
        return 1
    except KeyboardInterrupt:
        logger.error("db.cli.interrupted", command=args.command)
        return 130


if __name__ == "__main__":
    sys.exit(main())
