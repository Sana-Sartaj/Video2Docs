from dataclasses import dataclass, field

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from db.paths import migrations_dir

# Every table the schema (BLUEPRINT.md Section 5 / migrations 0001-0007) must contain.
EXPECTED_TABLES = frozenset(
    {
        "plans",
        "users",
        "subscriptions",
        "workspaces",
        "folders",
        "tags",
        "source_items",
        "source_item_tags",
        "chunks",
        "summaries",
        "key_terms",
        "flashcards",
        "quiz_questions",
        "diagrams",
        "review_schedules",
        "review_events",
        "quiz_attempts",
        "quiz_attempt_answers",
        "chat_sessions",
        "chat_messages",
        "usage_events",
        "notifications",
        "audit_log",
    }
)

EXPECTED_EXTENSIONS = frozenset({"pgcrypto", "citext", "pg_trgm", "vector"})

# Append-only tables that must be range-partitioned (DATABASE.md Section 7).
EXPECTED_PARTITIONED = frozenset({"review_events", "chat_messages", "usage_events", "audit_log"})


@dataclass
class VerificationReport:
    missing_tables: list[str] = field(default_factory=list)
    missing_extensions: list[str] = field(default_factory=list)
    unpartitioned_tables: list[str] = field(default_factory=list)
    revision_problem: str | None = None

    @property
    def ok(self) -> bool:
        return not (
            self.missing_tables
            or self.missing_extensions
            or self.unpartitioned_tables
            or self.revision_problem
        )

    def problems(self) -> list[str]:
        report: list[str] = []
        report.extend(f"missing table: {name}" for name in self.missing_tables)
        report.extend(f"missing extension: {name}" for name in self.missing_extensions)
        report.extend(f"table not partitioned: {name}" for name in self.unpartitioned_tables)
        if self.revision_problem:
            report.append(f"revision: {self.revision_problem}")
        return report


def _head_revision() -> str:
    config = Config()
    config.set_main_option("script_location", str(migrations_dir()))
    return ScriptDirectory.from_config(config).get_current_head() or "<none>"


def _applied_revision(conn) -> str | None:
    exists = conn.execute(text("SELECT to_regclass('public.alembic_version')")).scalar_one()
    if exists is None:
        return None
    return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()


def verify_schema(engine: Engine) -> VerificationReport:
    """Check the live database against the schema contract.

    A post-deploy gate: run after migrations to catch a partially applied
    or drifted schema before the application takes traffic.
    """
    report = VerificationReport()

    inspector = inspect(engine)
    present_tables = set(inspector.get_table_names())
    report.missing_tables = sorted(EXPECTED_TABLES - present_tables)

    with engine.connect() as conn:
        rows = conn.execute(text("SELECT extname FROM pg_extension"))
        present_extensions = {row[0] for row in rows}
        report.missing_extensions = sorted(EXPECTED_EXTENSIONS - present_extensions)

        rows = conn.execute(
            text(
                """
                SELECT c.relname
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind = 'p'
                """
            )
        )
        partitioned = {row[0] for row in rows}
        # Only flag tables that exist but aren't partitioned — a missing
        # table is already reported above, once.
        report.unpartitioned_tables = sorted((EXPECTED_PARTITIONED & present_tables) - partitioned)

        # Tables alone can't prove currency: a future revision that only adds
        # a column would leave every table present while the schema is stale.
        applied = _applied_revision(conn)
        head = _head_revision()
        if applied is None:
            report.revision_problem = "no alembic_version table — migrations never ran"
        elif applied != head:
            report.revision_problem = f"applied revision {applied} != head {head}"

    return report
