from pathlib import Path


def migrations_dir() -> Path:
    """Absolute path to this package's Alembic migrations directory.

    The migrations live next to (not inside) the installed package —
    libs/py/db/migrations/ — which works because uv installs workspace
    members in editable mode, so __file__ resolves into the source tree.
    """
    return Path(__file__).resolve().parents[2] / "migrations"


def alembic_ini() -> Path:
    return Path(__file__).resolve().parents[2] / "alembic.ini"
