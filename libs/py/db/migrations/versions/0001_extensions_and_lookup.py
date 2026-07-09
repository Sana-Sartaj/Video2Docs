"""extensions and lookup tables

Revision ID: 0001
Revises:
Create Date: 2026-07-09

Ports DATABASE.md Section 0 (extensions, shared `set_updated_at()` trigger)
and Section 2.1 (`plans`). Also defines `create_monthly_partition`, a small
reusable helper used by the migrations that create partitioned tables
(0005-0007) to create the current and next month's partition at apply time
— DATABASE.md's own DDL illustrates partitioning with a hardcoded
'2026-07-01' bound; a real migration can't hardcode a month, since it may be
applied in any month, so this computes it instead.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE EXTENSION IF NOT EXISTS pgcrypto;
        CREATE EXTENSION IF NOT EXISTS citext;
        CREATE EXTENSION IF NOT EXISTS pg_trgm;
        CREATE EXTENSION IF NOT EXISTS vector;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION set_updated_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION create_monthly_partition(parent_table text, month_start date)
        RETURNS void AS $$
        DECLARE
            partition_name text;
            month_end date;
        BEGIN
            partition_name := parent_table || '_' || to_char(month_start, 'YYYY_MM');
            month_end := month_start + INTERVAL '1 month';

            EXECUTE format(
                'CREATE TABLE IF NOT EXISTS %I PARTITION OF %I FOR VALUES FROM (%L) TO (%L)',
                partition_name, parent_table, month_start, month_end
            );
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.execute(
        """
        CREATE TABLE plans (
            id                            SMALLINT PRIMARY KEY,
            code                          TEXT NOT NULL UNIQUE,
            name                          TEXT NOT NULL,
            monthly_video_minutes_quota   INTEGER,
            monthly_pdf_pages_quota       INTEGER,
            price_cents                   INTEGER NOT NULL DEFAULT 0,
            features                      JSONB NOT NULL DEFAULT '{}',
            created_at                    TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at                    TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TRIGGER trg_plans_updated_at BEFORE UPDATE ON plans
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS plans;")
    op.execute("DROP FUNCTION IF EXISTS create_monthly_partition(text, date);")
    op.execute("DROP FUNCTION IF EXISTS set_updated_at();")
    op.execute(
        """
        DROP EXTENSION IF EXISTS vector;
        DROP EXTENSION IF EXISTS pg_trgm;
        DROP EXTENSION IF EXISTS citext;
        DROP EXTENSION IF EXISTS pgcrypto;
        """
    )
