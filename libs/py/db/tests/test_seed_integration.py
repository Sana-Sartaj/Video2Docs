"""Integration test: seeding is idempotent against a real database."""

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

from db.seed import PLANS, seed_plans
from db.session import make_session_factory, session_scope

pytestmark = pytest.mark.integration


def test_seed_twice_yields_exactly_three_plans(postgres_url: str, migrated_engine: Engine) -> None:
    factory = make_session_factory(postgres_url)

    for _ in range(2):
        with session_scope(factory) as session:
            seed_plans(session)

    with migrated_engine.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM plans")).scalar_one()
        codes = {row[0] for row in conn.execute(text("SELECT code FROM plans"))}

    assert count == len(PLANS)
    assert codes == {"free", "pro", "team"}
