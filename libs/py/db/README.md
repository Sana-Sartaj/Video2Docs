# Database Schema & Migration Module (`libs/py/db`)

Implements **BLUEPRINT.md §4.1** — the single source of schema truth. Owns the
*definitions* of all 23 tables; owns the *data* of none. Not an HTTP service:
its public API is the `db-tools` CLI plus a small in-process surface
(session factory, seed, verify) consumed by other modules and by CI/CD.

## Layout

```
libs/py/db/
├── alembic.ini                  # logging config for direct `alembic -c` use
├── migrations/
│   ├── env.py                   # resolves DATABASE_URL; no ORM metadata (raw-SQL migrations)
│   ├── script.py.mako
│   └── versions/
│       ├── 0001_extensions_and_lookup.py      # extensions, set_updated_at(), create_monthly_partition(), plans
│       ├── 0002_identity_and_billing.py       # users, subscriptions
│       ├── 0003_workspace_and_library.py      # workspaces, folders, tags, source_items, source_item_tags
│       ├── 0004_content_and_chunks.py         # chunks(vector 1024), summaries, key_terms, flashcards, quiz_questions, diagrams
│       ├── 0005_retention_and_assessment.py   # review_schedules, review_events*, quiz_attempts, quiz_attempt_answers
│       ├── 0006_chat.py                       # chat_sessions, chat_messages*
│       └── 0007_operations.py                 # usage_events*, notifications, audit_log*      (* = month-partitioned)
├── src/db/
│   ├── session.py               # engine/session factory + transactional session_scope()
│   ├── config.py                # MigrationSettings (DATABASE_URL)
│   ├── paths.py                 # locates migrations/ relative to the editable install
│   ├── migrate.py               # programmatic Alembic upgrade/downgrade/current
│   ├── seed.py                  # idempotent plans upsert (free/pro/team)
│   ├── verify.py                # schema-contract check → VerificationReport
│   └── cli.py                   # `db-tools` entrypoint
└── tests/                       # unit layer (no DB) + integration layer (testcontainers)
```

## Commands

```bash
make migrate            # db-tools migrate            → upgrade to head
make seed               # db-tools seed               → upsert plans (idempotent)
make verify-schema      # db-tools verify             → exit 1 on drift
make migrate-down REV=0003   # db-tools downgrade --revision 0003

# direct, with an explicit target:
uv run db-tools --database-url postgresql+psycopg://... migrate
```

`DATABASE_URL` (env or `.env`) is the default target. Deploy order:
**migrate → seed → verify** — verify is the post-deploy gate that blocks a
partially applied schema from taking traffic. It checks four things: all 23
tables exist, all 4 extensions are installed, the 4 append-only tables are
partitioned, and the applied Alembic revision equals this checkout's head
(so a deploy that shipped code expecting revision N against a database still
on N-1 fails loudly instead of at first query).

Security note: prefer the `DATABASE_URL` env var over `--database-url` in
production — CLI arguments are visible in process listings; env vars are
not. Neither the URL nor credentials are ever written to logs.

## Why raw SQL, not autogenerate

Migrations are hand-written SQL ported 1:1 from DATABASE.md/BLUEPRINT §5, and
`env.py` sets no ORM metadata, so `alembic revision --autogenerate` is
intentionally unsupported. Partial indexes, `GENERATED ALWAYS AS IDENTITY`,
CITEXT, pgvector HNSW options, declarative partitioning, and trigger DDL are
exactly the things autogenerate mangles or silently skips — and per
BLUEPRINT.md rule 16, database constraints are the last line of defense, so
they must land exactly as designed.

## Partitioned tables

`review_events`, `chat_messages`, `usage_events`, `audit_log` are RANGE-
partitioned by month. Migrations create the **current and next** month's
partitions via `create_monthly_partition(parent, month_start)` (defined in
0001). Creating each subsequent month's partition ahead of time is an
**operational task** — a scheduled job must call that function monthly; it is
deliberately not a migration.

## Seed data

`plans`: `free` (id 1 — `users.plan_id` defaults to 1, so this row must exist
before the first user), `pro` (id 2), `team` (id 3). Upserts by primary key —
rerunning updates quotas/prices in place and never duplicates. The free tier
is metered in minutes/pages (never item counts) per PRD §16.7.

## Testing

```bash
uv run pytest libs/py/db                      # everything
uv run pytest libs/py/db -m "not integration" # unit layer only (no Docker)
```

Unit layer (no DB): revision-chain linearity/single-head/downgrade presence,
seed invariants, VerificationReport behavior, CLI argument + error paths.
Integration layer (testcontainers, auto-skipped without Docker): full
upgrade → verify → downgrade-to-base → re-upgrade cycle, seed idempotency,
and one test per constraint class — CHECKs (media fields, chunk anchor, MCQ
options, ease-factor floor, grade range, confidence range, kind enums,
self-parent), UNIQUEs (email CITEXT, tags, chunk_index, live subscription),
FK delete behaviors (purge CASCADE, folder SET NULL, chunk SET NULL, plan
RESTRICT), and the `set_updated_at` trigger.

## Consuming this module (for feature modules)

- Get a session: `make_session_factory(settings.database_url)` once at
  startup, `session_scope(factory)` per unit of work.
- Do **not** define SQLAlchemy models for these tables here or elsewhere as a
  parallel source of truth — write repository-layer SQL against the migrated
  schema (BLUEPRINT.md rule 3).
- Schema changes = a new migration revision here, plus updating
  `verify.EXPECTED_TABLES` / `EXPECTED_PARTITIONED` and the constraint tests.
