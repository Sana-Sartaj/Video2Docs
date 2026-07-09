"""identity and billing

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-09

Ports DATABASE.md Section 2.2 (`users`) and 2.3 (`subscriptions`).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE users (
            id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            auth_provider_id  TEXT NOT NULL UNIQUE,
            email             CITEXT NOT NULL UNIQUE,
            display_name      TEXT,
            plan_id           SMALLINT NOT NULL REFERENCES plans(id) DEFAULT 1,
            locale            TEXT NOT NULL DEFAULT 'en',
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at        TIMESTAMPTZ
        );

        CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON users
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )

    op.execute(
        """
        CREATE TABLE subscriptions (
            id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id               UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            plan_id               SMALLINT NOT NULL REFERENCES plans(id),
            status                TEXT NOT NULL CHECK (status IN ('active','trialing','past_due','canceled')),
            external_billing_ref  TEXT,
            current_period_start  TIMESTAMPTZ NOT NULL,
            current_period_end    TIMESTAMPTZ NOT NULL,
            created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE UNIQUE INDEX uq_subscriptions_active_per_user
            ON subscriptions (user_id)
            WHERE status IN ('active','trialing','past_due');

        CREATE TRIGGER trg_subscriptions_updated_at BEFORE UPDATE ON subscriptions
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS subscriptions;")
    op.execute("DROP TABLE IF EXISTS users;")
