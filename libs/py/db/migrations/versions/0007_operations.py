"""operations: usage metering, notifications, audit log

Revision ID: 0007
Revises: 0006
Create Date: 2026-07-09

Ports DATABASE.md Sections 2.20 (`usage_events`, partitioned monthly), 2.21
(`notifications`), and 2.22 (`audit_log`, partitioned monthly).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE usage_events (
            id              UUID NOT NULL DEFAULT gen_random_uuid(),
            user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            source_item_id  UUID REFERENCES source_items(id) ON DELETE SET NULL,
            event_type      TEXT NOT NULL CHECK (event_type IN
                             ('video_minutes_processed','pdf_pages_processed','asr_minutes_used','llm_tokens_used')),
            quantity        NUMERIC(10,2) NOT NULL,
            occurred_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id, occurred_at)
        ) PARTITION BY RANGE (occurred_at);

        SELECT create_monthly_partition('usage_events', date_trunc('month', now())::date);
        SELECT create_monthly_partition('usage_events', (date_trunc('month', now()) + INTERVAL '1 month')::date);

        CREATE INDEX idx_usage_events_user_period ON usage_events(user_id, occurred_at);
        """
    )

    op.execute(
        """
        CREATE TABLE notifications (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            type        TEXT NOT NULL CHECK (type IN ('source_ready','review_due','quota_warning','source_failed')),
            payload     JSONB NOT NULL DEFAULT '{}',
            read_at     TIMESTAMPTZ,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE INDEX idx_notifications_user_unread ON notifications(user_id) WHERE read_at IS NULL;
        """
    )

    op.execute(
        """
        CREATE TABLE audit_log (
            id             UUID NOT NULL DEFAULT gen_random_uuid(),
            actor_user_id  UUID,
            action         TEXT NOT NULL,
            entity_type    TEXT NOT NULL,
            entity_id      UUID,
            metadata       JSONB NOT NULL DEFAULT '{}',
            created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id, created_at)
        ) PARTITION BY RANGE (created_at);

        SELECT create_monthly_partition('audit_log', date_trunc('month', now())::date);
        SELECT create_monthly_partition('audit_log', (date_trunc('month', now()) + INTERVAL '1 month')::date);

        CREATE INDEX idx_audit_log_entity ON audit_log(entity_type, entity_id);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS audit_log;")
    op.execute("DROP TABLE IF EXISTS notifications;")
    op.execute("DROP TABLE IF EXISTS usage_events;")
