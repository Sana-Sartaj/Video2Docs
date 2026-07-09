.PHONY: up down logs install install-js install-py lint format test typecheck migrate migrate-down seed verify-schema

up: ## Start the full local stack (Postgres, Redis, Temporal, core-api, worker, bff, web)
	docker compose up --build

down: ## Stop and remove the local stack
	docker compose down

logs: ## Tail logs from all services
	docker compose logs -f

install: install-js install-py ## Install all JS and Python dependencies locally (outside Docker)

install-js:
	pnpm install

install-py:
	uv sync --all-packages

lint: ## Lint both stacks
	pnpm lint
	uv run ruff check .

format: ## Format both stacks
	pnpm format
	uv run ruff format .

typecheck: ## Typecheck the TS stack
	pnpm typecheck

test: ## Run both stacks' test suites
	pnpm test
	uv run pytest

migrate: ## Apply all database migrations
	uv run db-tools migrate

migrate-down: ## Roll back the entire schema (REV=base by default)
	uv run db-tools downgrade --revision $(or $(REV),base)

seed: ## Upsert seed data (idempotent)
	uv run db-tools seed

verify-schema: ## Verify the live schema matches the contract
	uv run db-tools verify
