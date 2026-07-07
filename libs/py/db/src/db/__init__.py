"""Shared SQLAlchemy engine/session factory.

No ORM models live here — table definitions from DATABASE.md land in each
owning service/module as that module is implemented (e.g., `users` in
core_api/modules/identity). This package only provides the connection
plumbing every module needs, once.
"""
