"""Seed-data invariants — no database needed."""

from db.seed import PLANS


def test_three_launch_plans() -> None:
    assert [plan["code"] for plan in PLANS] == ["free", "pro", "team"]


def test_plan_ids_unique_and_stable() -> None:
    ids = [plan["id"] for plan in PLANS]
    assert ids == sorted(set(ids)), "plan ids must be unique and ordered"
    assert ids[0] == 1, "users.plan_id defaults to 1 — the free plan must be id 1"


def test_free_plan_is_metered_not_unlimited() -> None:
    free = PLANS[0]
    assert free["price_cents"] == 0
    # PRD Section 16 item 7: the free tier must be usage-metered.
    assert free["monthly_video_minutes_quota"] is not None
    assert free["monthly_pdf_pages_quota"] is not None


def test_paid_plans_have_positive_price() -> None:
    for plan in PLANS[1:]:
        assert plan["price_cents"] > 0
