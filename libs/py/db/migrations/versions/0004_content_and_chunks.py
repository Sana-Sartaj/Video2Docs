"""content and chunks

Revision ID: 0004
Revises: 0003
Create Date: 2026-07-09

Ports DATABASE.md Sections 2.9 (`chunks`), 2.10 (`summaries`), 2.11
(`key_terms`), 2.12 (`flashcards`), and 2.13 (`quiz_questions`) — the
retrieval unit and every artifact generated from it — plus `diagrams`
(BLUEPRINT.md Section 5: Mermaid sources, versioned like summaries).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE chunks (
            id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            source_item_id      UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
            chunk_index         INTEGER NOT NULL,
            content             TEXT NOT NULL,
            start_time_seconds  INTEGER,
            end_time_seconds    INTEGER,
            page_number         INTEGER,
            token_count         INTEGER NOT NULL,
            confidence          NUMERIC(3,2) CHECK (confidence BETWEEN 0 AND 1),
            embedding           vector(1024),
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (source_item_id, chunk_index),
            CONSTRAINT chk_chunk_anchor CHECK (
                (start_time_seconds IS NOT NULL AND end_time_seconds IS NOT NULL) OR
                (page_number IS NOT NULL)
            )
        );

        CREATE INDEX idx_chunks_source_item ON chunks(source_item_id);
        CREATE INDEX idx_chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
        CREATE INDEX idx_chunks_content_trgm ON chunks USING gin (content gin_trgm_ops);
        """
    )

    op.execute(
        """
        CREATE TABLE summaries (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            source_item_id  UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
            depth           TEXT NOT NULL CHECK (depth IN ('short','detailed','outline')),
            content         TEXT NOT NULL,
            version         INTEGER NOT NULL DEFAULT 1,
            grounded        BOOLEAN NOT NULL DEFAULT true,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (source_item_id, depth, version)
        );

        CREATE INDEX idx_summaries_source_item_latest ON summaries(source_item_id, depth, version DESC);
        """
    )

    op.execute(
        """
        CREATE TABLE key_terms (
            id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            source_item_id   UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
            term             TEXT NOT NULL,
            definition       TEXT NOT NULL,
            source_chunk_id  BIGINT REFERENCES chunks(id) ON DELETE SET NULL,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE INDEX idx_key_terms_source_item ON key_terms(source_item_id);
        """
    )

    op.execute(
        """
        CREATE TABLE flashcards (
            id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            source_item_id   UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
            source_chunk_id  BIGINT REFERENCES chunks(id) ON DELETE SET NULL,
            question         TEXT NOT NULL,
            answer           TEXT NOT NULL,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at       TIMESTAMPTZ
        );

        CREATE INDEX idx_flashcards_source_item ON flashcards(source_item_id) WHERE deleted_at IS NULL;

        CREATE TRIGGER trg_flashcards_updated_at BEFORE UPDATE ON flashcards
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )

    op.execute(
        """
        CREATE TABLE quiz_questions (
            id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            source_item_id   UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
            source_chunk_id  BIGINT REFERENCES chunks(id) ON DELETE SET NULL,
            question_type    TEXT NOT NULL CHECK (question_type IN ('mcq','short_answer')),
            question_text    TEXT NOT NULL,
            options          JSONB,
            correct_answer   TEXT NOT NULL,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at       TIMESTAMPTZ,
            CONSTRAINT chk_mcq_has_options CHECK (
                (question_type = 'mcq' AND options IS NOT NULL) OR (question_type = 'short_answer')
            )
        );

        CREATE INDEX idx_quiz_questions_source_item ON quiz_questions(source_item_id) WHERE deleted_at IS NULL;
        """
    )

    op.execute(
        """
        CREATE TABLE diagrams (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            source_item_id  UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
            kind            TEXT NOT NULL CHECK (kind IN ('concept_map','flowchart','timeline')),
            mermaid_source  TEXT NOT NULL,
            version         INTEGER NOT NULL DEFAULT 1,
            grounded        BOOLEAN NOT NULL DEFAULT true,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (source_item_id, kind, version)
        );

        CREATE INDEX idx_diagrams_source_item_latest ON diagrams(source_item_id, kind, version DESC);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS diagrams;")
    op.execute("DROP TABLE IF EXISTS quiz_questions;")
    op.execute("DROP TABLE IF EXISTS flashcards;")
    op.execute("DROP TABLE IF EXISTS key_terms;")
    op.execute("DROP TABLE IF EXISTS summaries;")
    op.execute("DROP TABLE IF EXISTS chunks;")
