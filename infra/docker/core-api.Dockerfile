# Development image for the core-api service (see ARCHITECTURE.md Section 1).
# Not production-hardened (no multi-stage slim build) — that's a later task
# once there's a service worth optimizing the image for.
FROM python:3.12-slim

RUN pip install --no-cache-dir uv

WORKDIR /app
COPY pyproject.toml uv.lock* ./
COPY libs/py ./libs/py
COPY services/core_api ./services/core_api

RUN uv sync --package core-api

WORKDIR /app/services/core_api
EXPOSE 8000

CMD ["uv", "run", "--project", "/app", "uvicorn", "core_api.main:app", \
     "--host", "0.0.0.0", "--port", "8000", "--reload"]
