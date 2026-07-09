"""Integration tests: migrations against a real Postgres 16 + pgvector.

Covers the Definition of Done from BLUEPRINT.md Section 4.1: up/down
reversibility, constraint firing, and schema verification.
"""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from db.verify import EXPECTED_TABLES, verify_schema

pytestmark = pytest.mark.integration


def test_upgrade_produces_verified_schema(migrated_engine: Engine) -> None:
    report = verify_schema(migrated_engine)
    assert report.ok, f"schema drift: {report.problems()}"


def test_full_downgrade_then_reupgrade(postgres_url: str, migrated_engine: Engine) -> None:
    from db.migrate import downgrade, upgrade

    downgrade(postgres_url, "base")
    engine = create_engine(postgres_url)
    try:
        with engine.connect() as conn:
            remaining = {
                row[0]
                for row in conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                )
            } - {"alembic_version"}
        assert not (remaining & EXPECTED_TABLES), f"downgrade left tables behind: {remaining}"
    finally:
        engine.dispose()

    upgrade(postgres_url)
    assert verify_schema(migrated_engine).ok


class TestConstraintsFire:
    """Each DATABASE.md constraint must reject its bad case at the database."""

    def _seed_minimal_graph(self, conn) -> dict[str, str]:
        conn.execute(
            text(
                "INSERT INTO plans (id, code, name) VALUES (1, 'free', 'Free') "
                "ON CONFLICT (id) DO NOTHING"
            )
        )
        user_id = conn.execute(
            text(
                "INSERT INTO users (auth_provider_id, email) "
                "VALUES (gen_random_uuid()::text, gen_random_uuid() || '@example.com') "
                "RETURNING id"
            )
        ).scalar_one()
        workspace_id = conn.execute(
            text("INSERT INTO workspaces (owner_id) VALUES (:uid) RETURNING id"),
            {"uid": user_id},
        ).scalar_one()
        return {"user_id": str(user_id), "workspace_id": str(workspace_id)}

    def test_source_item_media_fields_check(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = self._seed_minimal_graph(conn)
            with pytest.raises(Exception, match="chk_source_media_fields"):
                # A youtube item without an external_url must be rejected.
                conn.execute(
                    text(
                        "INSERT INTO source_items (workspace_id, source_type, title) "
                        "VALUES (:wid, 'youtube', 'no url')"
                    ),
                    {"wid": ids["workspace_id"]},
                )
            conn.rollback()

    def test_chunk_requires_anchor(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = self._seed_minimal_graph(conn)
            source_id = conn.execute(
                text(
                    "INSERT INTO source_items (workspace_id, source_type, title, external_url) "
                    "VALUES (:wid, 'youtube', 't', 'https://youtu.be/x') RETURNING id"
                ),
                {"wid": ids["workspace_id"]},
            ).scalar_one()
            with pytest.raises(Exception, match="chk_chunk_anchor"):
                conn.execute(
                    text(
                        "INSERT INTO chunks (source_item_id, chunk_index, content, token_count) "
                        "VALUES (:sid, 0, 'text', 10)"
                    ),
                    {"sid": source_id},
                )
            conn.rollback()

    def test_mcq_requires_options(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = self._seed_minimal_graph(conn)
            source_id = conn.execute(
                text(
                    "INSERT INTO source_items (workspace_id, source_type, title, external_url) "
                    "VALUES (:wid, 'youtube', 't', 'https://youtu.be/x') RETURNING id"
                ),
                {"wid": ids["workspace_id"]},
            ).scalar_one()
            with pytest.raises(Exception, match="chk_mcq_has_options"):
                conn.execute(
                    text(
                        "INSERT INTO quiz_questions "
                        "(source_item_id, question_type, question_text, correct_answer) "
                        "VALUES (:sid, 'mcq', 'q?', 'a')"
                    ),
                    {"sid": source_id},
                )
            conn.rollback()

    def test_ease_factor_floor(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = self._seed_minimal_graph(conn)
            source_id = conn.execute(
                text(
                    "INSERT INTO source_items (workspace_id, source_type, title, external_url) "
                    "VALUES (:wid, 'youtube', 't', 'https://youtu.be/x') RETURNING id"
                ),
                {"wid": ids["workspace_id"]},
            ).scalar_one()
            card_id = conn.execute(
                text(
                    "INSERT INTO flashcards (source_item_id, question, answer) "
                    "VALUES (:sid, 'q', 'a') RETURNING id"
                ),
                {"sid": source_id},
            ).scalar_one()
            with pytest.raises(Exception, match="ease_factor"):
                conn.execute(
                    text(
                        "INSERT INTO review_schedules (user_id, flashcard_id, ease_factor) "
                        "VALUES (:uid, :fid, 1.20)"
                    ),
                    {"uid": ids["user_id"], "fid": card_id},
                )
            conn.rollback()

    def test_one_live_subscription_per_user(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = self._seed_minimal_graph(conn)
            insert = text(
                "INSERT INTO subscriptions "
                "(user_id, plan_id, status, current_period_start, current_period_end) "
                "VALUES (:uid, 1, :status, now(), now() + interval '1 month')"
            )
            conn.execute(insert, {"uid": ids["user_id"], "status": "active"})
            # A second *canceled* row is fine; a second live row is not.
            conn.execute(insert, {"uid": ids["user_id"], "status": "canceled"})
            with pytest.raises(Exception, match="uq_subscriptions_active_per_user"):
                conn.execute(insert, {"uid": ids["user_id"], "status": "trialing"})
            conn.rollback()

    def test_purge_cascades_to_derived_artifacts(self, migrated_engine: Engine) -> None:
        with migrated_engine.begin() as conn:
            ids = self._seed_minimal_graph(conn)
            source_id = conn.execute(
                text(
                    "INSERT INTO source_items (workspace_id, source_type, title, external_url) "
                    "VALUES (:wid, 'youtube', 't', 'https://youtu.be/x') RETURNING id"
                ),
                {"wid": ids["workspace_id"]},
            ).scalar_one()
            conn.execute(
                text(
                    "INSERT INTO chunks (source_item_id, chunk_index, content, token_count, page_number) "
                    "VALUES (:sid, 0, 'text', 10, 1)"
                ),
                {"sid": source_id},
            )
            conn.execute(
                text(
                    "INSERT INTO flashcards (source_item_id, question, answer) "
                    "VALUES (:sid, 'q', 'a')"
                ),
                {"sid": source_id},
            )
            conn.execute(text("DELETE FROM source_items WHERE id = :sid"), {"sid": source_id})
            for table in ("chunks", "flashcards"):
                count = conn.execute(
                    text(f"SELECT count(*) FROM {table} WHERE source_item_id = :sid"),  # noqa: S608
                    {"sid": source_id},
                ).scalar_one()
                assert count == 0, f"{table} rows survived a purge"
