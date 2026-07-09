import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from db.config import get_settings

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# URL precedence: a programmatically supplied URL (db.migrate sets it on the
# Config — used by db-tools and the test fixtures) wins; then the DATABASE_URL
# env var (direct `alembic -c` usage); then the shared local-dev default.
database_url = (
    config.get_main_option("sqlalchemy.url")
    or os.environ.get("DATABASE_URL")
    or get_settings().database_url
)
config.set_main_option("sqlalchemy.url", database_url)

# No SQLAlchemy ORM metadata: this module manages schema via hand-written
# raw-SQL migrations (see db/README.md "Why raw SQL, not autogenerate"), so
# `alembic revision --autogenerate` is intentionally not supported here.
target_metadata = None


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
