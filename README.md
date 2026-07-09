# AI Learning Companion

Turn any educational resource (YouTube videos, PDFs, articles, podcasts, books, research papers) into an interactive learning workspace.

This repository contains the complete project foundation — schema migrations, auth/AI/storage/queue foundations, tooling, CI — and **no business features yet**. See [What's Deliberately Not Here Yet](#whats-deliberately-not-here-yet) for the build order.

## Documentation

**[BLUEPRINT.md](BLUEPRINT.md) is the implementation document** — read it before writing feature code. The background rationale lives in [PRD.md](PRD.md), [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE.md](DATABASE.md), and [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md); on any conflict, BLUEPRINT.md wins.

## Repository Layout

This is a two-language monorepo, matching ARCHITECTURE.md's stack decision (TypeScript for the web/gateway layer, Python for AI/processing) and its "modular monolith, not a microservices mesh" stance (see IMPLEMENTATION_ROADMAP.md's "How to Read This Roadmap"):

```
apps/
  web/                    Next.js frontend (IMPLEMENTATION_ROADMAP.md Tier 8)
  bff/                    Node/Fastify BFF & API gateway (Tier 7)
services/
  core_api/               Python/FastAPI modular monolith — identity, billing,
                           workspace, ingestion intake, generation (read),
                           retrieval, review, quiz, notification modules
                           (Tiers 1, 2, 5, 6). Each module in
                           core_api/src/core_api/modules/ owns its own
                           DATABASE.md tables and API surface.
workers/
  ingestion_pipeline/      Temporal worker: the source ingestion pipeline
                           (Tiers 3-4) — fetch/extraction, transcription/ASR,
                           chunking/embedding, generation, citation
                           verification activities, and the workflow that
                           orchestrates them.
libs/py/
  common/                 Shared settings base class, structured logging, error types
  db/                     Shared SQLAlchemy engine/session factory
  llm_gateway/            Provider-agnostic LLM interface (Tier 0, item 4)
  citation_verification/  Shared grounding-verification interface (Tier 4, item 13)
packages/ts/
  common/                 Shared ApiError/Result/Paginated helpers for web + bff
  types/                  Shared branded ID types for web + bff
infra/docker/              Dockerfiles for each deployable
.github/workflows/         CI (lint, typecheck, test — both stacks)
```

**Module boundaries are real even though there aren't 21 separate deployables.** Each `core_api/modules/*` package and each shared `libs/py/*`/`packages/ts/*` package owns its own tables/interface and can be pulled into its own service later without a rewrite — see IMPLEMENTATION_ROADMAP.md for the full rationale.

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and Docker Compose
- [Node.js 20](https://nodejs.org/) (see `.nvmrc`) and [pnpm](https://pnpm.io/) 9
- [Python 3.12](https://www.python.org/) (see `.python-version`) and [uv](https://docs.astral.sh/uv/)

## Getting Started

```bash
cp .env.example .env
# fill in provider keys as you need them — everything has a safe local default
# except external APIs (Clerk, Stripe, Anthropic, Voyage, Deepgram), which are
# only required once the feature that calls them is implemented.

make up
```

This starts Postgres (with `pgvector`), Redis, Temporal (+ Temporal UI on `:8080`), `core-api` (`:8000`), `worker`, `bff` (`:4000`), and `web` (`:3000`). Confirm the stack is healthy:

```bash
curl http://localhost:8000/healthz   # core-api
curl http://localhost:4000/healthz   # bff
```

### Local development without Docker

```bash
make install     # pnpm install + uv sync --all-packages
pnpm dev:web     # Next.js dev server
pnpm dev:bff     # BFF dev server (tsx watch)
uv run uvicorn core_api.main:app --app-dir services/core_api/src --reload
uv run python -m ingestion_pipeline.worker --directory workers/ingestion_pipeline/src
```

## Common Commands

| Command | What it does |
|---|---|
| `make lint` | ESLint (JS/TS) + Ruff check (Python) |
| `make format` | Prettier (JS/TS) + Ruff format (Python) |
| `make typecheck` | `tsc --noEmit` across all TS packages |
| `make test` | Vitest (JS/TS) + Pytest (Python) across all packages |
| `make migrate` | Apply all Alembic migrations (`db-tools migrate`) |
| `make seed` | Upsert seed data — plans (idempotent) |
| `make verify-schema` | Check the live DB against the schema contract |
| `make migrate-down REV=base` | Roll back migrations |
| `pnpm --filter <app> <script>` | Run a script in one JS/TS package only |
| `uv run pytest services/core_api` | Run tests for one Python package only |

Database integration tests (marked `integration`) need a running Docker daemon (testcontainers spins up Postgres 16 + pgvector); they're skipped automatically when Docker isn't available, and the unit layer still runs.

CI (`.github/workflows/ci.yml`) runs the same lint/format/typecheck/test commands on every push and pull request — nothing here is enforced only locally.

## Conventions

- **Linting/formatting are enforced, not optional.** ESLint + Prettier for TypeScript; Ruff (both `check` and `format`) for Python. Both are wired into CI.
- **Every service reads config through a typed settings object** (`pydantic-settings` in Python, a `zod`-validated schema in TypeScript) — never `os.environ`/`process.env` scattered through business code. See `services/core_api/src/core_api/config.py` and `apps/bff/src/config.ts` for the pattern to follow.
- **Structured JSON logging everywhere**, via the shared `common.logging` module in Python and `pino` in TypeScript — plain `print`/`console.log` in a service shouldn't make it through review.
- **Module boundaries are enforced socially, not just physically.** A module inside `core_api` should be called through its public interface, not by reaching into another module's internals — this is what makes the "split into a real service later" option real instead of theoretical.
- **Shared code goes in `libs/py/*` or `packages/ts/*`, not copy-pasted.** If you find yourself duplicating a helper across two services, that's a signal it belongs in a shared package.

## What's Deliberately Not Here Yet

Per BLUEPRINT.md §8, feature work proceeds in this order (step 1 — the schema & migration module — is **done**: migrations 0001–0007, seeds, `db-tools` CLI, constraint tests):

1. ~~Database Schema & Migration Module~~ ✅
2. LLM Gateway routing/fallback logic, Identity & Billing modules — client factories, auth foundations (BFF JWT middleware, core_api internal-token dependency), and event/storage foundations already exist to build on.
3. Workspace & Library module.
4. Citation Verification, Ingestion Intake, then the pipeline worker's activities (`activities/` and `workflows/` are documented stubs).
5. Retrieval/Chat, Review (SM-2), Quiz — parallel.
6. Generation reads, Notification, Export, then full BFF/web wiring.

See BLUEPRINT.md §8 for parallel tracks and the critical path, and §9 for the architecture rules every PR must follow.
