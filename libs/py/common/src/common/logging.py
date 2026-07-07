import logging
import sys

import structlog


def configure_logging(level: str = "info") -> None:
    """Configure structlog to emit JSON logs to stdout.

    Called once at process startup by each service's entrypoint (see
    core_api/main.py and ingestion_pipeline/worker.py) — never import this
    and call it from library code.
    """
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level.upper())
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level.upper())),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
