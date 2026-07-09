"""Integration tests: the remaining CHECK/UNIQUE/FK/trigger behaviors from
DATABASE.md Sections 3-5 not covered by test_migrations_integration.py.

Together the two files satisfy the Definition of Done (BLUEPRINT.md §4.1):
every constraint has a test proving it rejects — or enforces — its case.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Engine

pytestmark = pytest.mark.integration


def _seed_graph(conn) -> dict[str, str]:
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
    source_id = conn.execute(
        text(
            "INSERT INTO source_items (workspace_id, source_type, title, external_url) "
            "VALUES (:wid, 'youtube', 't', 'https://youtu.be/x') RETURNING id"
        ),
        {"wid": workspace_id},
    ).scalar_one()
    return {
        "user_id": str(user_id),
        "workspace_id": str(workspace_id),
        "source_id": str(source_id),
    }


class TestUniqueness:
    def test_tag_names_unique_per_workspace(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = _seed_graph(conn)
            insert = text("INSERT INTO tags (workspace_id, name) VALUES (:wid, 'physics')")
            conn.execute(insert, {"wid": ids["workspace_id"]})
            with pytest.raises(Exception, match="tags_workspace_id_name_key|duplicate key"):
                conn.execute(insert, {"wid": ids["workspace_id"]})
            conn.rollback()

    def test_chunk_index_unique_per_source(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = _seed_graph(conn)
            insert = text(
                "INSERT INTO chunks (source_item_id, chunk_index, content, token_count, page_number) "
                "VALUES (:sid, 0, 'text', 10, 1)"
            )
            conn.execute(insert, {"sid": ids["source_id"]})
            with pytest.raises(Exception, match="duplicate key"):
                conn.execute(insert, {"sid": ids["source_id"]})
            conn.rollback()

    def test_email_unique_case_insensitively(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO plans (id, code, name) VALUES (1, 'free', 'Free') "
                    "ON CONFLICT (id) DO NOTHING"
                )
            )
            insert = text(
                "INSERT INTO users (auth_provider_id, email) "
                "VALUES (gen_random_uuid()::text, :email)"
            )
            conn.execute(insert, {"email": "Case.Test@Example.com"})
            # CITEXT: same address in different case must collide.
            with pytest.raises(Exception, match="duplicate key"):
                conn.execute(insert, {"email": "case.test@example.com"})
            conn.rollback()


class TestChecks:
    def test_folder_cannot_be_its_own_parent(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = _seed_graph(conn)
            folder_id = conn.execute(
                text("INSERT INTO folders (workspace_id, name) VALUES (:wid, 'f') RETURNING id"),
                {"wid": ids["workspace_id"]},
            ).scalar_one()
            with pytest.raises(Exception, match="chk_folder_not_own_parent"):
                conn.execute(
                    text("UPDATE folders SET parent_id = id WHERE id = :fid"),
                    {"fid": folder_id},
                )
            conn.rollback()

    def test_review_grade_range(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = _seed_graph(conn)
            card_id = conn.execute(
                text(
                    "INSERT INTO flashcards (source_item_id, question, answer) "
                    "VALUES (:sid, 'q', 'a') RETURNING id"
                ),
                {"sid": ids["source_id"]},
            ).scalar_one()
            schedule_id = conn.execute(
                text(
                    "INSERT INTO review_schedules (user_id, flashcard_id) "
                    "VALUES (:uid, :fid) RETURNING id"
                ),
                {"uid": ids["user_id"], "fid": card_id},
            ).scalar_one()
            with pytest.raises(Exception, match="grade"):
                conn.execute(
                    text(
                        "INSERT INTO review_events "
                        "(review_schedule_id, user_id, flashcard_id, grade) "
                        "VALUES (:rsid, :uid, :fid, 6)"
                    ),
                    {"rsid": schedule_id, "uid": ids["user_id"], "fid": card_id},
                )
            conn.rollback()

    def test_extraction_confidence_range(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = _seed_graph(conn)
            with pytest.raises(Exception, match="extraction_confidence"):
                conn.execute(
                    text("UPDATE source_items SET extraction_confidence = 1.01 WHERE id = :sid"),
                    {"sid": ids["source_id"]},
                )
            conn.rollback()

    def test_diagram_kind_enumeration(self, migrated_engine: Engine) -> None:
        with migrated_engine.connect() as conn:
            ids = _seed_graph(conn)
            with pytest.raises(Exception, match="diagrams_kind_check"):
                conn.execute(
                    text(
                        "INSERT INTO diagrams (source_item_id, kind, mermaid_source) "
                        "VALUES (:sid, 'pie_chart', 'graph TD')"
                    ),
                    {"sid": ids["source_id"]},
                )
            conn.rollback()


class TestDeleteBehaviors:
    def test_folder_delete_unfiles_source_items(self, migrated_engine: Engine) -> None:
        """DATABASE.md Section 4: folders -> source_items is SET NULL, not CASCADE."""
        with migrated_engine.begin() as conn:
            ids = _seed_graph(conn)
            folder_id = conn.execute(
                text("INSERT INTO folders (workspace_id, name) VALUES (:wid, 'f') RETURNING id"),
                {"wid": ids["workspace_id"]},
            ).scalar_one()
            conn.execute(
                text("UPDATE source_items SET folder_id = :fid WHERE id = :sid"),
                {"fid": folder_id, "sid": ids["source_id"]},
            )
            conn.execute(text("DELETE FROM folders WHERE id = :fid"), {"fid": folder_id})
            remaining_folder = conn.execute(
                text("SELECT folder_id FROM source_items WHERE id = :sid"),
                {"sid": ids["source_id"]},
            ).scalar_one()
            assert remaining_folder is None, "source item should be unfiled, not deleted"

    def test_chunk_delete_orphans_but_keeps_flashcard(self, migrated_engine: Engine) -> None:
        """DATABASE.md Section 4: chunks -> flashcards is SET NULL — re-chunking
        must never destroy generated content the user already studied."""
        with migrated_engine.begin() as conn:
            ids = _seed_graph(conn)
            chunk_id = conn.execute(
                text(
                    "INSERT INTO chunks (source_item_id, chunk_index, content, token_count, page_number) "
                    "VALUES (:sid, 0, 'text', 10, 1) RETURNING id"
                ),
                {"sid": ids["source_id"]},
            ).scalar_one()
            card_id = conn.execute(
                text(
                    "INSERT INTO flashcards (source_item_id, source_chunk_id, question, answer) "
                    "VALUES (:sid, :cid, 'q', 'a') RETURNING id"
                ),
                {"sid": ids["source_id"], "cid": chunk_id},
            ).scalar_one()
            conn.execute(text("DELETE FROM chunks WHERE id = :cid"), {"cid": chunk_id})
            row = conn.execute(
                text("SELECT source_chunk_id FROM flashcards WHERE id = :fid"),
                {"fid": card_id},
            ).one()
            assert row[0] is None, "flashcard should survive with a nulled anchor"

    def test_plan_referenced_by_user_cannot_be_deleted(self, migrated_engine: Engine) -> None:
        """DATABASE.md Section 4: plans -> users has no cascade (RESTRICT)."""
        with migrated_engine.connect() as conn:
            _seed_graph(conn)
            with pytest.raises(Exception, match="violates foreign key"):
                conn.execute(text("DELETE FROM plans WHERE id = 1"))
            conn.rollback()


class TestTriggers:
    def test_updated_at_advances_on_update(self, migrated_engine: Engine) -> None:
        """The shared set_updated_at() trigger (DATABASE.md Section 0) must fire."""
        with migrated_engine.begin() as conn:
            ids = _seed_graph(conn)
            before = conn.execute(
                text("SELECT updated_at FROM source_items WHERE id = :sid"),
                {"sid": ids["source_id"]},
            ).scalar_one()
            # Force a visibly later clock: the trigger uses now(), which is
            # frozen per-transaction, so compare via clock_timestamp instead.
            conn.execute(
                text(
                    "UPDATE source_items SET title = 'renamed', "
                    "updated_at = updated_at - INTERVAL '1 hour' WHERE id = :sid"
                ),
                {"sid": ids["source_id"]},
            )
            after = conn.execute(
                text("SELECT updated_at FROM source_items WHERE id = :sid"),
                {"sid": ids["source_id"]},
            ).scalar_one()
            # The trigger overwrote our attempt to backdate it.
            assert after >= before, "set_updated_at trigger did not fire"
