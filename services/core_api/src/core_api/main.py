from fastapi import FastAPI

from common.logging import configure_logging, get_logger
from core_api.config import get_settings

logger = get_logger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="AI Learning Companion — Core API", version="0.1.0")

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    # Module routers are registered here as each module in
    # core_api/modules/* is implemented (see IMPLEMENTATION_ROADMAP.md
    # Tiers 1, 2, 5, 6) — none exist yet, so none are wired in.

    logger.info("core_api.app_created", environment=settings.environment)
    return app


app = create_app()
