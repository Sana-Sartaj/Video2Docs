"""Shared SQLAlchemy engine/session factory, and the Database Schema &
Migration Module (IMPLEMENTATION_ROADMAP.md Tier 0, item 1).

No ORM model *classes* live here — table definitions from DATABASE.md are
applied as raw-SQL Alembic migrations (see ../migrations/) rather than
SQLAlchemy declarative models, so that every constraint/index/partition
DATABASE.md specifies is applied exactly as designed instead of being
translated through an ORM abstraction. Feature modules (e.g. `users` in
core_api/modules/identity) read/write these tables via the session factory
below, using hand-written queries or their own lightweight row types — not
by importing ORM models from this package.
"""

from db.session import make_session_factory, session_scope

__all__ = ["make_session_factory", "session_scope"]
