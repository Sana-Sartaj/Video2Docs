from sqlalchemy import text
from sqlalchemy.orm import Session

from common.logging import get_logger

logger = get_logger(__name__)

# The three launch tiers from PRD.md Section 14. NULL quota = unlimited.
# Quotas are usage-metered (minutes/pages), never item counts — PRD Section 16, item 7.
PLANS = [
    {
        "id": 1,
        "code": "free",
        "name": "Free",
        "monthly_video_minutes_quota": 120,
        "monthly_pdf_pages_quota": 200,
        "price_cents": 0,
    },
    {
        "id": 2,
        "code": "pro",
        "name": "Pro",
        "monthly_video_minutes_quota": None,
        "monthly_pdf_pages_quota": None,
        "price_cents": 1200,
    },
    {
        "id": 3,
        "code": "team",
        "name": "Team",
        "monthly_video_minutes_quota": None,
        "monthly_pdf_pages_quota": None,
        "price_cents": 2500,
    },
]

_UPSERT_PLAN = text(
    """
    INSERT INTO plans (id, code, name, monthly_video_minutes_quota,
                       monthly_pdf_pages_quota, price_cents)
    VALUES (:id, :code, :name, :monthly_video_minutes_quota,
            :monthly_pdf_pages_quota, :price_cents)
    ON CONFLICT (id) DO UPDATE SET
        code = EXCLUDED.code,
        name = EXCLUDED.name,
        monthly_video_minutes_quota = EXCLUDED.monthly_video_minutes_quota,
        monthly_pdf_pages_quota = EXCLUDED.monthly_pdf_pages_quota,
        price_cents = EXCLUDED.price_cents
    """
)


def seed_plans(session: Session) -> int:
    """Upsert the launch plans. Idempotent: safe to run on every deploy."""
    for plan in PLANS:
        session.execute(_UPSERT_PLAN, plan)
    logger.info("db.seed.plans_upserted", count=len(PLANS))
    return len(PLANS)
