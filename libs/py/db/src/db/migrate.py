from alembic import command
from alembic.config import Config

from common.logging import get_logger
from db.paths import migrations_dir

logger = get_logger(__name__)


def _alembic_config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", str(migrations_dir()))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def upgrade(database_url: str, revision: str = "head") -> None:
    logger.info("db.migrate.upgrade", revision=revision)
    command.upgrade(_alembic_config(database_url), revision)


def downgrade(database_url: str, revision: str) -> None:
    logger.info("db.migrate.downgrade", revision=revision)
    command.downgrade(_alembic_config(database_url), revision)


def current(database_url: str) -> None:
    command.current(_alembic_config(database_url), verbose=True)
