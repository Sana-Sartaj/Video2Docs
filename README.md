# AI Learning Companion

Turn any educational resource (YouTube videos, PDFs, articles, podcasts, books, research papers) into an interactive learning workspace.

This repository is initialized and ready for feature development. It contains **no business logic yet** — see [Repository Status](#repository-status) below for exactly what does and doesn't exist.

## Documentation

Read these in order before writing feature code — each one's decisions constrain the next:

1. [PRD.md](PRD.md) — product requirements, personas, MVP scope, locked decisions
2. [ARCHITECTURE.md](ARCHITECTURE.md) — system architecture, technology choices, trade-offs
3. [DATABASE.md](DATABASE.md) — full PostgreSQL schema, ER diagram, vector store design
4. [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) — module breakdown, dependency-ordered build sequence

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
| `pnpm --filter <app> <script>` | Run a script in one JS/TS package only |
| `uv run pytest services/core_api` | Run tests for one Python package only |

CI (`.github/workflows/ci.yml`) runs the same lint/format/typecheck/test commands on every push and pull request — nothing here is enforced only locally.

## Conventions

- **Linting/formatting are enforced, not optional.** ESLint + Prettier for TypeScript; Ruff (both `check` and `format`) for Python. Both are wired into CI.
- **Every service reads config through a typed settings object** (`pydantic-settings` in Python, a `zod`-validated schema in TypeScript) — never `os.environ`/`process.env` scattered through business code. See `services/core_api/src/core_api/config.py` and `apps/bff/src/config.ts` for the pattern to follow.
- **Structured JSON logging everywhere**, via the shared `common.logging` module in Python and `pino` in TypeScript — plain `print`/`console.log` in a service shouldn't make it through review.
- **Module boundaries are enforced socially, not just physically.** A module inside `core_api` should be called through its public interface, not by reaching into another module's internals — this is what makes the "split into a real service later" option real instead of theoretical.
- **Shared code goes in `libs/py/*` or `packages/ts/*`, not copy-pasted.** If you find yourself duplicating a helper across two services, that's a signal it belongs in a shared package.

## What's Deliberately Not Here Yet

Per IMPLEMENTATION_ROADMAP.md's dependency ordering, feature work should proceed roughly in this order:

1. Database migrations implementing the schema in DATABASE.md (not yet created — this repo has migration *tooling* space reserved but no migrations, since populating the full schema is feature work for whoever starts Tier 1).
2. Identity & Billing modules (Tier 1).
3. Workspace & Library module (Tier 2).
4. Ingestion pipeline (Tier 3) — the worker's `activities/` and `workflows/` packages are empty stubs with docstrings pointing at what each one will do.
5. Generation & Citation Verification (Tier 4).
6. Retrieval, Review, Quiz (Tier 5).
7. Notification, Export, full BFF/web wiring (Tiers 6-8).

See IMPLEMENTATION_ROADMAP.md for the full numbered build order, parallel tracks, and critical path.
