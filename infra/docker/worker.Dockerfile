# Development image for the ingestion-pipeline Temporal worker (see
# ARCHITECTURE.md Section 8 and IMPLEMENTATION_ROADMAP.md Tier 3).
FROM python:3.12-slim

RUN pip install --no-cache-dir uv

WORKDIR /app
COPY pyproject.toml uv.lock* ./
COPY libs/py ./libs/py
COPY workers/ingestion_pipeline ./workers/ingestion_pipeline

RUN uv sync --package ingestion-pipeline

WORKDIR /app/workers/ingestion_pipeline

CMD ["uv", "run", "--project", "/app", "python", "-m", "ingestion_pipeline.worker"]
