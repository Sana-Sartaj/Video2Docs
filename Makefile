.PHONY: up down logs install install-js install-py lint format test typecheck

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
