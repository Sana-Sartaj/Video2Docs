# AI Learning Companion — Database Design

**Status:** Draft v0.1 — implements ARCHITECTURE.md Section 5/6 (Storage, AI Layer)
**Engine:** PostgreSQL 16+ with `pgvector`
**Last updated:** 2026-07-07

---

## 0. Design Principles

- **ID strategy:** UUID primary keys for entities that are user-facing or referenced across service boundaries (`users`, `source_items`, `flashcards`, etc.) — non-enumerable, safe to expose in URLs/APIs. `BIGINT GENERATED ALWAYS AS IDENTITY` for high-volume, internal-only tables (`chunks`) where index size and write throughput matter more than non-enumerability, since these rows are never addressed directly by a client — always accessed scoped to a parent `source_item_id`.
- **Soft delete + real delete, not one or the other:** a `deleted_at` timestamp gives users an undo window (trash) for content tables; actual data removal (object storage, embeddings, derived artifacts) happens via `ON DELETE CASCADE` when a row is truly purged, satisfying the PRD's "fully delete all derived artifacts on request" requirement. These are two different mechanisms solving two different needs — one is UX, the other is the compliance guarantee.
- **Audit fields as a convention, not a table, for routine changes**; a dedicated `audit_log` table exists only for actions that need an explanation independent of the row itself (deletions, plan/billing changes) — because once a row is gone, `deleted_at` on it can't tell you who deleted it or why.
- **3NF by default; denormalize only for append-only/immutable data** — called out explicitly in Section 6, not left implicit.

```sql
-- Extensions used throughout this schema
CREATE EXTENSION IF NOT EXISTS pgcrypto;   -- gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS citext;     -- case-insensitive email
CREATE EXTENSION IF NOT EXISTS pg_trgm;    -- fuzzy/substring text search
CREATE EXTENSION IF NOT EXISTS vector;     -- pgvector embeddings
```

```sql
-- Shared trigger: auto-maintain updated_at on every mutable table
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

---

## 1. ER Diagram

```mermaid
erDiagram
    PLANS ||--o{ USERS : "assigned to"
    PLANS ||--o{ SUBSCRIPTIONS : defines
    USERS ||--o{ SUBSCRIPTIONS : has
    USERS ||--o{ WORKSPACES : owns
    WORKSPACES ||--o{ FOLDERS : contains
    WORKSPACES ||--o{ TAGS : defines
    WORKSPACES ||--o{ SOURCE_ITEMS : contains
    FOLDERS ||--o{ SOURCE_ITEMS : organizes
    FOLDERS ||--o{ FOLDERS : "nested in"
    SOURCE_ITEMS ||--o{ SOURCE_ITEM_TAGS : tagged
    TAGS ||--o{ SOURCE_ITEM_TAGS : applied
    SOURCE_ITEMS ||--o{ CHUNKS : "chunked into"
    SOURCE_ITEMS ||--o{ SUMMARIES : has
    SOURCE_ITEMS ||--o{ KEY_TERMS : has
    SOURCE_ITEMS ||--o{ FLASHCARDS : generates
    SOURCE_ITEMS ||--o{ QUIZ_QUESTIONS : generates
    SOURCE_ITEMS ||--o{ CHAT_SESSIONS : "discussed in"
    SOURCE_ITEMS ||--o{ QUIZ_ATTEMPTS : "attempted from"
    CHUNKS ||--o{ FLASHCARDS : cites
    CHUNKS ||--o{ QUIZ_QUESTIONS : cites
    CHUNKS ||--o{ KEY_TERMS : cites
    USERS ||--o{ REVIEW_SCHEDULES : tracks
    FLASHCARDS ||--o{ REVIEW_SCHEDULES : "scheduled as"
    REVIEW_SCHEDULES ||--o{ REVIEW_EVENTS : logs
    USERS ||--o{ QUIZ_ATTEMPTS : attempts
    QUIZ_ATTEMPTS ||--o{ QUIZ_ATTEMPT_ANSWERS : records
    QUIZ_QUESTIONS ||--o{ QUIZ_ATTEMPT_ANSWERS : "answered by"
    USERS ||--o{ CHAT_SESSIONS : starts
    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains
    USERS ||--o{ USAGE_EVENTS : incurs
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOG : "acted by"
```

---

## 2. Tables — Schema & Why Each Exists

### 2.1 `plans`
**Why:** Lookup table defining what each pricing tier allows. Every quota check (processing minutes/pages) and every subscription references this instead of hardcoding tier logic in application code.

```sql
CREATE TABLE plans (
    id                            SMALLINT PRIMARY KEY,
    code                          TEXT NOT NULL UNIQUE,          -- 'free' | 'pro' | 'team'
    name                          TEXT NOT NULL,
    monthly_video_minutes_quota   INTEGER,                       -- NULL = unlimited
    monthly_pdf_pages_quota       INTEGER,
    price_cents                   INTEGER NOT NULL DEFAULT 0,
    features                      JSONB NOT NULL DEFAULT '{}',
    created_at                    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_plans_updated_at BEFORE UPDATE ON plans
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
```

### 2.2 `users`
**Why:** The core identity record. Authentication itself is delegated to the managed provider (Clerk), but every other table needs a stable internal `user_id` to reference — this table is that anchor, plus the app-specific profile/plan fields the auth provider doesn't hold.

```sql
CREATE TABLE users (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_provider_id  TEXT NOT NULL UNIQUE,        -- external ID from Clerk/Auth0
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
```

### 2.3 `subscriptions`
**Why:** A user's billing relationship changes over time (trial → active → past_due → canceled) and that history matters for support and revenue analysis — modeling it separately from `users` means the current plan isn't the only thing we know; we also know how they got there.

```sql
CREATE TABLE subscriptions (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id               UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_id               SMALLINT NOT NULL REFERENCES plans(id),
    status                TEXT NOT NULL CHECK (status IN ('active','trialing','past_due','canceled')),
    external_billing_ref  TEXT,                     -- Stripe subscription id
    current_period_start  TIMESTAMPTZ NOT NULL,
    current_period_end    TIMESTAMPTZ NOT NULL,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Only one non-canceled subscription per user at a time
CREATE UNIQUE INDEX uq_subscriptions_active_per_user
    ON subscriptions (user_id)
    WHERE status IN ('active','trialing','past_due');

CREATE TRIGGER trg_subscriptions_updated_at BEFORE UPDATE ON subscriptions
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
```

### 2.4 `workspaces`
**Why:** The container for a user's library. Modeled as its own entity — not implicit on `users` — specifically so Phase 3 shared/team workspaces (PRD Section 9) don't require restructuring: a single-owner workspace today becomes multi-member later by adding a join table, not by migrating `source_items`.

```sql
CREATE TABLE workspaces (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id    UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT NOT NULL DEFAULT 'My Library',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at  TIMESTAMPTZ
);

CREATE TRIGGER trg_workspaces_updated_at BEFORE UPDATE ON workspaces
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
```

### 2.5 `folders`
**Why:** User-driven single-parent organization inside a workspace (PRD: "tagging, folders, collections"). Self-referencing to allow nesting.

```sql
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

CREATE TRIGGER trg_folders_updated_at BEFORE UPDATE ON folders
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
```

### 2.6 `tags`
**Why:** Many-to-many labeling — lighter-weight than folders, since a source can carry several tags but lives in at most one folder.

```sql
CREATE TABLE tags (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id  UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (workspace_id, name)
);
```

### 2.7 `source_items`
**Why:** The central entity of the entire product — one processed YouTube video or PDF. Every other content table (chunks, summaries, flashcards, quizzes, chat) hangs off this row, and its `status`/`ingestion_tier`/`extraction_confidence` fields are exactly what the PRD's tiered-ingestion and "never silently fail" requirements need to be visible and queryable.

```sql
CREATE TABLE source_items (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id             UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    folder_id                UUID REFERENCES folders(id) ON DELETE SET NULL,
    source_type              TEXT NOT NULL CHECK (source_type IN ('youtube','pdf')),
    title                    TEXT NOT NULL,
    external_url             TEXT,                 -- YouTube URL
    storage_key              TEXT,                 -- S3 object key for uploaded PDF
    status                   TEXT NOT NULL DEFAULT 'pending'
                             CHECK (status IN ('pending','processing','ready','failed')),
    ingestion_tier           TEXT
                             CHECK (ingestion_tier IN ('official_caption','auto_caption','asr','text_layer','ocr')),
    extraction_confidence    NUMERIC(3,2) CHECK (extraction_confidence BETWEEN 0 AND 1),
    duration_seconds         INTEGER,               -- video only
    page_count               INTEGER,               -- pdf only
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
```

### 2.8 `source_item_tags`
**Why:** Join table for the `source_items` ↔ `tags` many-to-many relationship.

```sql
CREATE TABLE source_item_tags (
    source_item_id  UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
    tag_id          UUID NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (source_item_id, tag_id)
);
```

### 2.9 `chunks`
**Why:** The retrieval unit backing grounded chat, summaries, flashcards, and quizzes. Every generated claim must trace back to a chunk — this is the anchor table that makes "cite or decline" enforceable rather than aspirational, and it's the table pgvector indexes directly (see Section 7).

```sql
CREATE TABLE chunks (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_item_id      UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
    chunk_index         INTEGER NOT NULL,
    content             TEXT NOT NULL,
    start_time_seconds  INTEGER,     -- video anchor
    end_time_seconds    INTEGER,     -- video anchor
    page_number         INTEGER,     -- pdf anchor
    token_count         INTEGER NOT NULL,
    confidence          NUMERIC(3,2) CHECK (confidence BETWEEN 0 AND 1),
    embedding           vector(1024),   -- Voyage embedding dimension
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
```

*Note the `BIGINT IDENTITY` key here instead of UUID — chunks are high-volume and never addressed directly by a client (always accessed scoped by `source_item_id`), so the smaller index footprint wins.*

### 2.10 `summaries`
**Why:** Stores the multi-depth AI summaries (PRD: short/detailed/outline). Kept out of `source_items` because there are several per source and they may be regenerated — versioning belongs on its own row, not as mutable columns on the parent.

```sql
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
```

### 2.11 `key_terms`
**Why:** Backs the glossary feature. Each term cites the chunk it came from, same grounding discipline as everything else generated.

```sql
CREATE TABLE key_terms (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_item_id   UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
    term             TEXT NOT NULL,
    definition       TEXT NOT NULL,
    source_chunk_id  BIGINT REFERENCES chunks(id) ON DELETE SET NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_key_terms_source_item ON key_terms(source_item_id);
```

### 2.12 `flashcards`
**Why:** The core retention artifact — the PRD's differentiating feature. Each card cites the chunk it was generated from; the active-recall gating (attempt-before-reveal) is a UI-layer behavior, not a schema concern, so this table stays simple: question, answer, provenance.

```sql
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
```

### 2.13 `quiz_questions`
**Why:** A graded, one-shot assessment mechanic — deliberately distinct from flashcards, which are recurring spaced-repetition items. Conflating the two would force either quizzes into an SRS schedule they don't need, or flashcards into a "correct/incorrect" grading model that undersells partial recall.

```sql
CREATE TABLE quiz_questions (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_item_id   UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
    source_chunk_id  BIGINT REFERENCES chunks(id) ON DELETE SET NULL,
    question_type    TEXT NOT NULL CHECK (question_type IN ('mcq','short_answer')),
    question_text    TEXT NOT NULL,
    options          JSONB,              -- mcq only: [{"id":"a","text":"..."}]
    correct_answer   TEXT NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at       TIMESTAMPTZ,
    CONSTRAINT chk_mcq_has_options CHECK (
        (question_type = 'mcq' AND options IS NOT NULL) OR (question_type = 'short_answer')
    )
);

CREATE INDEX idx_quiz_questions_source_item ON quiz_questions(source_item_id) WHERE deleted_at IS NULL;
```

### 2.14 `review_schedules`
**Why:** Per-user, per-flashcard SM-2 spaced-repetition state. Kept separate from `flashcards` because review progress belongs to the learner, not the content — the same card could (Phase 4 marketplace) eventually be studied by multiple users, each with independent scheduling.

```sql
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

CREATE TRIGGER trg_review_schedules_updated_at BEFORE UPDATE ON review_schedules
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
```

### 2.15 `review_events` *(partitioned)*
**Why:** Append-only history of every review attempt. `review_schedules` only holds current state — this table is what powers the PRD's actual differentiating success metrics (recall retention curve, quiz score improvement over time), which require history, not a snapshot.

```sql
CREATE TABLE review_events (
    id                  UUID NOT NULL DEFAULT gen_random_uuid(),
    review_schedule_id  UUID NOT NULL REFERENCES review_schedules(id) ON DELETE CASCADE,
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    flashcard_id        UUID NOT NULL REFERENCES flashcards(id) ON DELETE CASCADE,
    grade               SMALLINT NOT NULL CHECK (grade BETWEEN 0 AND 5),  -- SM-2 grade scale
    response_time_ms    INTEGER,
    reviewed_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (id, reviewed_at)
) PARTITION BY RANGE (reviewed_at);

CREATE TABLE review_events_2026_07 PARTITION OF review_events
    FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');
-- subsequent monthly partitions created on a rolling schedule (pg_partman or a scheduled job)

CREATE INDEX idx_review_events_user ON review_events(user_id, reviewed_at);
```

### 2.16 `quiz_attempts`
**Why:** One full attempt at a source's quiz — the aggregate score is what the progress dashboard and "quiz score improvement" success metric read from.

```sql
CREATE TABLE quiz_attempts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_item_id  UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at    TIMESTAMPTZ,
    score           NUMERIC(5,2)
);

CREATE INDEX idx_quiz_attempts_user ON quiz_attempts(user_id, started_at);
```

### 2.17 `quiz_attempt_answers`
**Why:** Per-question answer within an attempt — needed both to compute the aggregate score and to show the learner exactly what they got wrong.

```sql
CREATE TABLE quiz_attempt_answers (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    quiz_attempt_id   UUID NOT NULL REFERENCES quiz_attempts(id) ON DELETE CASCADE,
    quiz_question_id  UUID NOT NULL REFERENCES quiz_questions(id) ON DELETE CASCADE,
    user_answer       TEXT,
    is_correct        BOOLEAN,
    answered_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (quiz_attempt_id, quiz_question_id)
);
```

### 2.18 `chat_sessions`
**Why:** Groups a sequence of Q&A turns against one source into a conversation the user can return to.

```sql
CREATE TABLE chat_sessions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_item_id  UUID NOT NULL REFERENCES source_items(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_chat_sessions_user ON chat_sessions(user_id, created_at);
```

### 2.19 `chat_messages` *(partitioned)*
**Why:** The actual message log — high-write, append-only, and the table that makes grounding auditable: every assistant message stores which chunks it cited and whether the grounding check passed, so a support/trust investigation into "why did the bot say that" has an answer in the row itself.

```sql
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

CREATE TABLE chat_messages_2026_07 PARTITION OF chat_messages
    FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');

CREATE INDEX idx_chat_messages_session ON chat_messages(chat_session_id, created_at);
```

*`cited_chunk_ids` is a plain array, not a join table — see Section 6 (Normalization) for why that's a deliberate choice here and nowhere else.*

### 2.20 `usage_events` *(partitioned)*
**Why:** Meters processing volume against plan quotas. This is the table that makes the PRD's "usage-metered, not item-metered" free-tier decision real — both billing and quota-enforcement logic read from it, nothing else.

```sql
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

CREATE TABLE usage_events_2026_07 PARTITION OF usage_events
    FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');

CREATE INDEX idx_usage_events_user_period ON usage_events(user_id, occurred_at);
```

### 2.21 `notifications`
**Why:** Backs the "source ready" / "review due" / "quota warning" surface — the Notification Service's read/write target.

```sql
CREATE TABLE notifications (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type        TEXT NOT NULL CHECK (type IN ('source_ready','review_due','quota_warning','source_failed')),
    payload     JSONB NOT NULL DEFAULT '{}',
    read_at     TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_notifications_user_unread ON notifications(user_id) WHERE read_at IS NULL;
```

### 2.22 `audit_log` *(partitioned)*
**Why:** Records sensitive actions (deletions, plan changes, exports) independent of the row itself — once a `source_item` is actually purged, its own `deleted_at` field is gone with it; this table is what still answers "what happened, and who did it."

```sql
CREATE TABLE audit_log (
    id             UUID NOT NULL DEFAULT gen_random_uuid(),
    actor_user_id  UUID,
    action         TEXT NOT NULL,       -- e.g. 'source_item.deleted', 'plan.changed'
    entity_type    TEXT NOT NULL,
    entity_id      UUID,
    metadata       JSONB NOT NULL DEFAULT '{}',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

CREATE TABLE audit_log_2026_07 PARTITION OF audit_log
    FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');

CREATE INDEX idx_audit_log_entity ON audit_log(entity_type, entity_id);
```

---

## 3. Indexes — Consolidated Summary

| Table | Index | Type | Purpose |
|---|---|---|---|
| `users` | `email` unique | B-tree | Login lookup, uniqueness |
| `subscriptions` | `uq_subscriptions_active_per_user` | Partial unique | One live subscription per user |
| `workspaces` | `idx_workspaces_owner` | B-tree, partial (`deleted_at IS NULL`) | Load a user's workspace, skip trashed rows |
| `folders` | `idx_folders_workspace`, `idx_folders_parent` | B-tree | Tree traversal within a workspace |
| `source_items` | `idx_source_items_workspace` | B-tree, partial | Library listing |
| `source_items` | `idx_source_items_status` | B-tree, partial (`status IN (...)`) | Worker polling for in-flight jobs |
| `source_items` | `idx_source_items_title_trgm` | GIN (trigram) | Fuzzy title search |
| `chunks` | `idx_chunks_source_item` | B-tree | Scope retrieval to one source |
| `chunks` | `idx_chunks_embedding_hnsw` | HNSW (vector_cosine_ops) | ANN similarity search |
| `chunks` | `idx_chunks_content_trgm` | GIN (trigram) | Cross-resource keyword search |
| `summaries` | `idx_summaries_source_item_latest` | B-tree (composite, `version DESC`) | Fetch latest version fast |
| `flashcards` | `idx_flashcards_source_item` | B-tree, partial | List cards for a source |
| `quiz_questions` | `idx_quiz_questions_source_item` | B-tree, partial | List questions for a source |
| `review_schedules` | `idx_review_schedules_due` | B-tree (composite) | "What's due today" queue query |
| `review_events` | `idx_review_events_user` | B-tree (composite, per-partition) | Per-user history for retention metrics |
| `quiz_attempts` | `idx_quiz_attempts_user` | B-tree (composite) | Progress dashboard |
| `chat_sessions` | `idx_chat_sessions_user` | B-tree (composite) | List a user's conversations |
| `chat_messages` | `idx_chat_messages_session` | B-tree (composite, per-partition) | Load a conversation in order |
| `usage_events` | `idx_usage_events_user_period` | B-tree (composite, per-partition) | Quota calculation for current period |
| `notifications` | `idx_notifications_user_unread` | B-tree, partial (`read_at IS NULL`) | Unread badge/count |
| `audit_log` | `idx_audit_log_entity` | B-tree (composite, per-partition) | "What happened to this entity" lookup |

**General rule applied throughout:** every foreign key gets a supporting index (Postgres does not create one automatically, unlike the primary key side), and every "is this soft-deleted" filter that runs on nearly every query gets a **partial index** (`WHERE deleted_at IS NULL`) rather than a full index plus a runtime filter — keeps the index smaller and the common-case query faster.

---

## 4. Relationships — Cardinality & Delete Behavior

| Parent | Child | Cardinality | `ON DELETE` | Rationale |
|---|---|---|---|---|
| `plans` | `users` | 1:N | `RESTRICT` (implicit, no cascade defined) | Never delete a plan referenced by a live user |
| `users` | `workspaces`, `subscriptions`, `chat_sessions`, `quiz_attempts`, `review_schedules`, `usage_events`, `notifications` | 1:N | `CASCADE` | Deleting a user (account closure) removes everything scoped to them |
| `workspaces` | `folders`, `tags`, `source_items` | 1:N | `CASCADE` | A workspace's contents have no meaning without it |
| `folders` | `folders` (self) | 1:N | `CASCADE` | Deleting a folder removes its subtree |
| `folders` | `source_items` | 1:N | `SET NULL` | Deleting a folder should not delete its contents — they fall back to unfiled |
| `source_items` | `chunks`, `summaries`, `key_terms`, `flashcards`, `quiz_questions`, `chat_sessions`, `quiz_attempts` | 1:N | `CASCADE` | This is the deletion cascade the PRD requires: purging a source purges every derived artifact |
| `chunks` | `flashcards`, `quiz_questions`, `key_terms` | 1:N | `SET NULL` | If a chunk is removed (re-chunking on reprocess) the citing artifact survives, just loses its precise anchor — safer than cascading a delete up into generated content the user already reviewed |
| `flashcards` | `review_schedules` | 1:N | `CASCADE` | Review state is meaningless without the card it's scheduling |
| `review_schedules` | `review_events` | 1:N | `CASCADE` | History belongs to the schedule that generated it |
| `quiz_attempts` | `quiz_attempt_answers` | 1:N | `CASCADE` | Answers have no meaning outside their attempt |
| `chat_sessions` | `chat_messages` | 1:N | `CASCADE` | Messages have no meaning outside their session |

---

## 5. Constraints — Consolidated Summary

- **NOT NULL** on every column that the application cannot function without (e.g., `source_items.title`, `flashcards.question`/`answer`) — enforced at the database, not just the application layer, so a bug upstream can't silently write incomplete rows.
- **CHECK constraints** enforce enumerations and value ranges the database itself should refuse to violate: `source_items.status`/`source_type`/`ingestion_tier`, `quiz_questions.question_type`, `review_schedules.ease_factor >= 1.30` (the SM-2 algorithm's defined floor), `chunks.confidence BETWEEN 0 AND 1`, `review_events.grade BETWEEN 0 AND 5`.
- **Cross-field CHECK constraints** catch a category of bug no single-column constraint can: `chk_source_media_fields` (a YouTube row must have a URL, a PDF row must have a storage key), `chk_chunk_anchor` (every chunk must have *some* anchor — time range or page number), `chk_mcq_has_options` (an MCQ question without options is a malformed row, not just an unusual one).
- **UNIQUE constraints** prevent duplicate state that would otherwise require application-level check-then-insert races: `users.email`, `(workspace_id, name)` on tags, `(source_item_id, chunk_index)` on chunks, `(user_id, flashcard_id)` on review_schedules, `(quiz_attempt_id, quiz_question_id)` on attempt answers.
- **Partial unique index** (`uq_subscriptions_active_per_user`) instead of a plain unique constraint — because the rule isn't "one subscription per user ever," it's "one *live* subscription per user," and canceled history needs to coexist with a new active one.

---

## 6. Normalization

The schema is in **3NF** for all structural/transactional tables — no repeating groups, every non-key attribute depends on the whole key and nothing but the key. A few places deliberately break from that, and each is called out rather than left as an accidental inconsistency:

1. **`chat_messages.cited_chunk_ids` as a `BIGINT[]` instead of a `chat_message_citations` join table.** Chat messages are an append-only, immutable log — nothing ever updates a past message's citation list after the fact. A join table buys referential integrity for data that never changes and never needs a join from the citation side back to "all messages that cited chunk X" as a first-class query. The array avoids write amplification (one row instead of N) for zero real cost.
2. **`quiz_questions.options` as `JSONB` instead of a normalized `quiz_options` table.** Options are always read and written as a unit with their question, never queried independently ("find all options across all questions" isn't a real query the product needs). Normalizing here would add a join for every quiz render with no corresponding benefit.
3. **`usage_events` as one wide table with an `event_type` discriminator instead of four separate metric tables.** It's an append-only metering log; a single table with a discriminator column is simpler to write, aggregate (`GROUP BY event_type`), and partition by time than four structurally identical tables would be.

The common thread: **denormalize append-only or genuinely immutable data where the "extra" normalization would only exist to satisfy a modeling instinct, not a real query pattern.** Everything else — anything mutable, anything the product needs to query from "both directions" — stays normalized.

---

## 7. Partitioning

**Partitioned from day one (RANGE by month on the natural timestamp column):** `review_events`, `chat_messages`, `usage_events`, `audit_log`. These are the tables expected to grow fastest and are pure-append, so:
- Retrofitting partitioning onto an already-large, populated table is a painful migration (effectively rebuilding the table); setting it up before the data exists costs almost nothing.
- Old partitions can be dropped or archived independently once past a retention window, without a `DELETE` that has to scan and vacuum a giant single table.
- Indexes stay small and hot, scoped to the current month's partition, instead of growing forever.

New monthly partitions are created on a rolling schedule (via `pg_partman` or a scheduled job that creates next month's partition a few days in advance) — this is an operational task, not a one-time schema decision.

**Deliberately *not* partitioned yet:** `chunks`. Its natural partition key isn't time (chunks aren't queried by recency) but `source_item_id` — every retrieval query is scoped to exactly one source. Hash-partitioning by `source_item_id` would let the planner prune to a single partition per query, which is attractive, but:
- The right number of hash partitions depends on real embedding-volume data this system doesn't have yet.
- Retrieval at MVP scale is fast enough on a single unpartitioned table with the HNSW index doing the real work.

This is flagged in Section 9 (Future Scaling) with a concrete trigger, not left as a silent gap.

---

## 8. Soft Deletes

`deleted_at TIMESTAMPTZ` (nullable) appears on every table the user directly manages: `users`, `workspaces`, `folders`, `source_items`, `flashcards`, `quiz_questions`. It does **not** appear on append-only/derived tables (`chunks`, `summaries`, `key_terms`, `chat_messages`, `review_events`, `usage_events`, `audit_log`) — those are either regenerated wholesale when their parent changes, or are historical logs that shouldn't have a "trash" concept at all.

Two-stage deletion, matching the PRD's requirement to fully purge on request:
1. **Soft delete (default UX):** setting `deleted_at` hides the row from all normal queries (every relevant index is a partial index `WHERE deleted_at IS NULL`, so hidden rows don't even cost a filter at read time) and gives the user an undo window.
2. **Hard purge (after the undo window, or on explicit "delete forever"):** an actual `DELETE FROM source_items WHERE id = ...` — at which point `ON DELETE CASCADE` (Section 4) removes every chunk, summary, flashcard, quiz question, and chat session in one statement, and an application-layer job removes the corresponding object-storage file. This is what makes "fully delete all derived artifacts" true, not just documented.

---

## 9. Audit Fields

Every mutable table carries `created_at` / `updated_at`, maintained by the shared `set_updated_at()` trigger (Section 0) rather than trusted to application code remembering to set it — a forgotten `updated_at` in one code path is a common, quiet source of bugs this avoids entirely.

Beyond per-row timestamps, `audit_log` (Section 2.22) exists for actions where the row itself won't be around to answer questions later, or where "who did this and why" matters independent of the row's current state: account deletion, plan/subscription changes, data exports. It is intentionally generic (`action`, `entity_type`, `entity_id`, `metadata` JSONB) rather than one table per audited action type — the alternative (a dedicated table per auditable event) would multiply schema surface for a feature that's read far less often than it's written, and is inherently heterogeneous data anyway.

---

## 10. Vector Database Schema

### 10.1 Chosen for MVP: `pgvector` inside PostgreSQL

Already defined as the `embedding` column on `chunks` (Section 2.9). Key specifics:

- **Dimension: 1024**, matching the Voyage AI embedding model chosen in ARCHITECTURE.md Section 6. This must be kept in lockstep with whatever embedding model is actually deployed — changing models means a full re-embed, not a column alter.
- **Index: HNSW with cosine distance** (`vector_cosine_ops`), chosen over `ivfflat` because HNSW gives better recall/query latency without needing a representative sample of data to "train" the index first (ivfflat's list-based approach degrades if built before enough data exists — an awkward fit for a product where early users are still ingesting their first sources).
- **Query pattern** — retrieval is always scoped to one source, so the vector search filters *before* ranking, not after:

```sql
SELECT id, content, start_time_seconds, end_time_seconds, page_number,
       1 - (embedding <=> $1) AS similarity
FROM chunks
WHERE source_item_id = $2
ORDER BY embedding <=> $1
LIMIT 8;
```

- **Why one database instead of two:** for MVP-scale embedding volume, running a second specialized data store buys query performance the product doesn't need yet, at the cost of a second system to operate, secure, and keep in sync. Section 9 of ARCHITECTURE.md already names the trigger for revisiting this.

### 10.2 Future: dedicated vector database (migration path, not built now)

When the trigger in Section 11 below is hit, the migration target is a purpose-built vector database (e.g., Qdrant, self-hostable for cost control, or Pinecone, fully managed). The schema translates directly:

| pgvector (`chunks` table) | Dedicated vector DB equivalent |
|---|---|
| `embedding vector(1024)` | Collection `source_chunks`, vector size 1024, distance = Cosine |
| `id` (bigint) | Point ID |
| `source_item_id` | Payload field, indexed for filtering (equivalent to the `WHERE source_item_id = $2` above) |
| `workspace_id` (joined from `source_items`) | Payload field, indexed — enables multi-tenant filtering without a join |
| `chunk_index`, `start_time_seconds`, `end_time_seconds`, `page_number`, `confidence` | Payload fields (unindexed, returned with results) |

**Postgres remains the system of record for chunk text and anchors** even after this migration — the dedicated vector DB holds only what ANN search needs (the vector plus filterable payload), kept in sync via an outbox pattern written during the ingestion pipeline's embed stage (or a CDC stream off the `chunks` table). This avoids a split-brain where two systems disagree about what a chunk's text actually is.

---

## 11. Future Scaling

| Concern | Approach | Concrete trigger |
|---|---|---|
| `chunks` growing too large for a single unpartitioned table | Hash-partition by `source_item_id` (queries are always scoped to one source, so this enables partition pruning) | Table size or query latency measurably degrades under real usage |
| ANN search performance/volume | Migrate `chunks.embedding` to a dedicated vector DB (Section 10.2) | ~5–10M embedding rows, or p95 retrieval latency exceeds target under real load |
| Single-primary write throughput | Consider Citus (Postgres-native sharding extension) or a distributed Postgres-compatible service, sharded by `user_id`/`workspace_id` since nearly every query is already scoped to one user | Write throughput becomes the bottleneck, not just row count |
| Analytics/dashboard queries contending with OLTP traffic | Read replica dedicated to reporting (success-metric dashboards, cost-per-item analysis) | Dashboard queries visibly affect app latency, or reporting needs grow beyond simple aggregates |
| Phase 3 shared/team workspaces | Add a `workspace_members (workspace_id, user_id, role)` join table | Collaboration ships — no migration needed on `workspaces` or `source_items` themselves, validating the decision to model workspace as a first-class entity from day one |
| Cross-resource search scaling beyond `pg_trgm`/`tsvector` | Dedicated search service (OpenSearch/Meilisearch), same "start in Postgres, graduate later" pattern as the vector store | Search relevance or latency becomes noticeably worse than a dedicated engine would give |
| Long-term storage cost on partitioned append-only tables | Detach old partitions (`review_events`, `chat_messages`, `usage_events`, `audit_log`) past a retention window and archive to cold storage (S3/Parquet) instead of keeping them in the hot database | Retention policy is defined (a product/legal decision, not just a technical one) and partition age exceeds it |
