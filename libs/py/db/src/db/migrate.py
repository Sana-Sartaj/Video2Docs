from alembic import command
from alembic.config import Config

from common.logging import get_logger
from db.paths import migrations_dir

logger = get_logger(__name__)


def _alembic_config(database_url: str) -> Config:
    scripts = migrations_dir()
    if not scripts.is_dir():
        # Editable installs (uv workspace) resolve this next to the package;
        # a non-editable/wheel install would not ship migrations/ and must
        # fail with a clear message instead of a cryptic Alembic error.
        raise FileNotFoundError(
            f"migrations directory not found at {scripts} — the db package "
            "must be installed editable (uv workspace) to run migrations"
        )
    config = Config()
    config.set_main_option("script_location", str(scripts))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def upgrade(database_url: str, revision: str = "head") -> None:
    logger.info("db.migrate.upgrade_started", revision=revision)
    command.upgrade(_alembic_config(database_url), revision)
    logger.info("db.migrate.upgrade_completed", revision=revision)


def downgrade(database_url: str, revision: str) -> None:
    logger.info("db.migrate.downgrade_started", revision=revision)
    command.downgrade(_alembic_config(database_url), revision)
    logger.info("db.migrate.downgrade_completed", revision=revision)


def current(database_url: str) -> None:
    command.current(_alembic_config(database_url), verbose=True)
