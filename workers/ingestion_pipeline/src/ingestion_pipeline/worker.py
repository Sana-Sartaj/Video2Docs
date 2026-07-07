import asyncio

from temporalio.client import Client
from temporalio.worker import Worker

from common.logging import configure_logging, get_logger
from ingestion_pipeline.config import get_settings

logger = get_logger(__name__)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    client = await Client.connect(settings.temporal_address)

    # Workflows and activities are registered here as they're implemented —
    # see ingestion_pipeline/workflows/ and ingestion_pipeline/activities/,
    # and IMPLEMENTATION_ROADMAP.md Tier 3 (items 9-12) and Tier 4 (item 13-14)
    # for the pipeline stages this worker will eventually run.
    worker = Worker(
        client,
        task_queue=settings.task_queue,
        workflows=[],
        activities=[],
    )

    logger.info("ingestion_pipeline.worker_starting", task_queue=settings.task_queue)
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
