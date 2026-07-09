"""workspace and library

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-09

Ports DATABASE.md Sections 2.4 (`workspaces`), 2.5 (`folders`), 2.6 (`tags`),
2.7 (`source_items`), and 2.8 (`source_item_tags`).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE workspaces (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            owner_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name        TEXT NOT NULL DEFAULT 'My Library',
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at  TIMESTAMPTZ
        );

        CREATE INDEX idx_workspaces_owner ON workspaces(owner_id) WHERE deleted_at IS NULL;

        CREATE TRIGGER trg_workspaces_updated_at BEFORE UPDATE ON workspaces
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )

    op.execute(
        """
        CREATE TABLE folders (
            id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id  UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            parent_id     UUID REFERENCES folders(id) ON DELETE CASCADE,
            name          TEXT NOT NULL,
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at    TIMESTAMPTZ,
            CONSTRAINT chk_folder_not_own_parent CHECK (id <> parent_id)
        );

        CREATE INDEX idx_folders_workspace ON folders(workspace_id) WHERE deleted_at IS NULL;
        CREATE INDEX idx_folders_parent ON folders(parent_id);

        CREATE TRIGGER trg_folders_updated_at BEFORE UPDATE ON folders
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )

    op.execute(
        """
        CREATE TABLE tags (
            id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id  UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            name          TEXT NOT NULL,
            created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (workspace_id, name)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE source_items (
            id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            workspace_id             UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            folder_id                UUID REFERENCES folders(id) ON DELETE SET NULL,
            source_type              TEXT NOT NULL CHECK (source_type IN ('youtube','pdf')),
            title                    TEXT NOT NULL,
            external_url             TEXT,
            storage_key              TEXT,
            status                   TEXT NOT NULL DEFAULT 'pending'
                                     CHECK (status IN ('pending','processing','ready','failed')),
            ingestion_tier           TEXT
                                     CHECK (ingestion_tier IN ('official_caption','auto_caption','asr','text_layer','ocr')),
            extraction_confidence    NUMERIC(3,2) CHECK (extraction_confidence BETWEEN 0 AND 1),
            duration_seconds         INTEGER,
            page_count               INTEGER,
            error_message            TEXT,
            processing_started_at    TIMESTAMPTZ,
            processing_completed_at  TIMESTAMPTZ,
            created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at               TIMESTAMPTZ,
            CONSTRAINT chk_source_media_fields CHECK (
                (source_type = 'youtube' AND external_url IS NOT NULL) OR
                (source_type = 'pdf' AND storage_key IS NOT NULL)
            )
        );

        CREATE INDEX idx_source_items_workspace ON source_items(workspace_id) WHERE deleted_at IS NULL;
        CREATE INDEX idx_source_items_status ON source_items(status) WHERE status IN ('pending','processing');
        CREATE INDEX idx_source_items_title_trgm ON source_items USING gin (title gin_trgm_ops);

        CREATE TRIGGER trg_source_items_updated_at BEFORE UPDATE ON source_items
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )

    op.execute(
        """
        CREATE TABLE source_item_tags (
            source_item_id  UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
            tag_id          UUID NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
            PRIMARY KEY (source_item_id, tag_id)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS source_item_tags;")
    op.execute("DROP TABLE IF EXISTS source_items;")
    op.execute("DROP TABLE IF EXISTS tags;")
    op.execute("DROP TABLE IF EXISTS folders;")
    op.execute("DROP TABLE IF EXISTS workspaces;")
