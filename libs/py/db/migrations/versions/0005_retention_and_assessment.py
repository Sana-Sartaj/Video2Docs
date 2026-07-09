"""retention and assessment

Revision ID: 0005
Revises: 0004
Create Date: 2026-07-09

Ports DATABASE.md Sections 2.14 (`review_schedules`), 2.15 (`review_events`,
partitioned monthly), 2.16 (`quiz_attempts`), and 2.17
(`quiz_attempt_answers`). Partitions for the current and next month are
created via the `create_monthly_partition` helper from revision 0001 —
subsequent months are an operational task (scheduled job), not a migration.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE review_schedules (
            id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id           UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            flashcard_id      UUID NOT NULL REFERENCES flashcards(id) ON DELETE CASCADE,
            ease_factor       NUMERIC(4,2) NOT NULL DEFAULT 2.50 CHECK (ease_factor >= 1.30),
            interval_days     INTEGER NOT NULL DEFAULT 0 CHECK (interval_days >= 0),
            repetitions       INTEGER NOT NULL DEFAULT 0 CHECK (repetitions >= 0),
            due_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
            last_reviewed_at  TIMESTAMPTZ,
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (user_id, flashcard_id)
        );

        CREATE INDEX idx_review_schedules_due ON review_schedules(user_id, due_at);
        CREATE INDEX idx_review_schedules_flashcard ON review_schedules(flashcard_id);

        CREATE TRIGGER trg_review_schedules_updated_at BEFORE UPDATE ON review_schedules
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
        """
    )

    op.execute(
        """
        CREATE TABLE review_events (
            id                  UUID NOT NULL DEFAULT gen_random_uuid(),
            review_schedule_id  UUID NOT NULL REFERENCES review_schedules(id) ON DELETE CASCADE,
            user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            flashcard_id        UUID NOT NULL REFERENCES flashcards(id) ON DELETE CASCADE,
            grade               SMALLINT NOT NULL CHECK (grade BETWEEN 0 AND 5),
            response_time_ms    INTEGER,
            reviewed_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (id, reviewed_at)
        ) PARTITION BY RANGE (reviewed_at);

        SELECT create_monthly_partition('review_events', date_trunc('month', now())::date);
        SELECT create_monthly_partition('review_events', (date_trunc('month', now()) + INTERVAL '1 month')::date);

        CREATE INDEX idx_review_events_user ON review_events(user_id, reviewed_at);
        """
    )

    op.execute(
        """
        CREATE TABLE quiz_attempts (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            source_item_id  UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
            started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            completed_at    TIMESTAMPTZ,
            score           NUMERIC(5,2)
        );

        CREATE INDEX idx_quiz_attempts_user ON quiz_attempts(user_id, started_at);
        CREATE INDEX idx_quiz_attempts_source_item ON quiz_attempts(source_item_id);
        """
    )

    op.execute(
        """
        CREATE TABLE quiz_attempt_answers (
            id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            quiz_attempt_id   UUID NOT NULL REFERENCES quiz_attempts(id) ON DELETE CASCADE,
            quiz_question_id  UUID NOT NULL REFERENCES quiz_questions(id) ON DELETE CASCADE,
            user_answer       TEXT,
            is_correct        BOOLEAN,
            answered_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (quiz_attempt_id, quiz_question_id)
        );

        CREATE INDEX idx_quiz_attempt_answers_question ON quiz_attempt_answers(quiz_question_id);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS quiz_attempt_answers;")
    op.execute("DROP TABLE IF EXISTS quiz_attempts;")
    op.execute("DROP TABLE IF EXISTS review_events;")
    op.execute("DROP TABLE IF EXISTS review_schedules;")
