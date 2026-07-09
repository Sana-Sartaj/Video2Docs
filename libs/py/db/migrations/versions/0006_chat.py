"""chat sessions and messages

Revision ID: 0006
Revises: 0005
Create Date: 2026-07-09

Ports DATABASE.md Sections 2.18 (`chat_sessions`) and 2.19 (`chat_messages`,
partitioned monthly). `cited_chunk_ids` is a deliberate denormalization for
an append-only log — see DATABASE.md Section 6.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE chat_sessions (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            source_item_id  UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE INDEX idx_chat_sessions_user ON chat_sessions(user_id, created_at);
        CREATE INDEX idx_chat_sessions_source_item ON chat_sessions(source_item_id);
        """
    )

    op.execute(
        """
        CREATE TABLE chat_messages (
            id               UUID NOT NULL DEFAULT gen_random_uuid(),
            chat_session_id  UUID NOT NULL,
            role             TEXT NOT NULL CHECK (role IN ('user','assistant')),
            content          TEXT NOT NULL,
            cited_chunk_ids  BIGINT[],
            grounded         BOOLEAN,
            created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id, created_at),
            FOREIGN KEY (chat_session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
        ) PARTITION BY RANGE (created_at);

        SELECT create_monthly_partition('chat_messages', date_trunc('month', now())::date);
        SELECT create_monthly_partition('chat_messages', (date_trunc('month', now()) + INTERVAL '1 month')::date);

        CREATE INDEX idx_chat_messages_session ON chat_messages(chat_session_id, created_at);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chat_messages;")
    op.execute("DROP TABLE IF EXISTS chat_sessions;")
