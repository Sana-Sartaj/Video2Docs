# AI Learning Companion — Implementation Blueprint

**Status:** v1.0 — the single implementation document. Supersedes ARCHITECTURE.md / DATABASE.md / IMPLEMENTATION_ROADMAP.md as the day-to-day reference (those remain as background rationale; on any conflict, this file wins).
**Consistent with:** the repository scaffolding already committed (monorepo: `apps/`, `services/`, `workers/`, `libs/`, `packages/`).
**Last updated:** 2026-07-09

---

## 1. Overall System Overview

### Architecture

A **modular monolith + one worker pool**, not a microservices mesh. Four deployables:

1. **`web`** — Next.js frontend.
2. **`bff`** — Node/Fastify gateway: auth enforcement, rate limiting, routing, response shaping.
3. **`core_api`** — Python/FastAPI application housing all domain modules (identity, billing, workspace, ingestion intake, generation reads, retrieval/chat, review, quiz, notification). Modules have hard boundaries (own tables, own routers, no cross-module internals) so any one can be extracted later without rewrite.
4. **`ingestion_pipeline`** — Python Temporal worker running the async AI pipeline (fetch → transcribe → chunk → embed → generate → verify).

Shared infrastructure: PostgreSQL 16 + pgvector (single system of record, including vectors), Redis (cache/quotas/job status), Temporal (durable workflows), S3 (raw media + exports), SQS/SNS (cross-module events).

### Major components & data flow

```
Browser → Cloudflare (CDN/WAF) → bff → core_api ──sync reads/writes──→ Postgres
                                          │
                                          └─ ingestion intake ──starts──→ Temporal workflow
                                                                             │
                                              ┌──────── worker activities ───┘
                                              ▼
                    YouTube/S3 → transcript → chunks+embeddings → Postgres(pgvector)
                                              → summaries/flashcards/quizzes/diagrams → verify → ready
                                              → event: source.ready → notification module → user
```

### AI processing flow (summary; full detail in §7)

Every source follows: **ingest → extract text (tiered) → chunk (anchor-preserving) → embed → generate artifacts → verify grounding → publish workspace**. Every LLM call goes through the LLM Gateway (`libs/py/llm_gateway`); every generated claim passes citation verification (`libs/py/citation_verification`) before a user sees it. **Cite-or-decline is enforced by architecture, not by prompting.**

### Request lifecycle (interactive request, e.g. chat)

1. Browser → Cloudflare → `bff`: session token validated (Clerk), plan-tier rate limit + quota checked (Redis).
2. `bff` → `core_api` retrieval module: cache check (Redis, keyed on question-hash + source_id + model version).
3. Miss → pgvector top-k search scoped to `source_item_id` → prompt assembly → LLM Gateway → citation verification → persist `chat_message` (with `cited_chunk_ids`, `grounded`) → cache → respond.
4. Unanswerable from source → explicit decline, never a fabricated answer.

Async lifecycle (ingestion): intake validates + quota-checks → creates `source_items` row (`pending`) → starts Temporal workflow → client polls `GET /v1/sources/{id}` (status backed by Redis) → on completion, `source.ready` event → notification.

---

## 2. Technology Decisions

| Component | Choice | Why |
|---|---|---|
| **Frontend** | Next.js 15 / React 19 / TypeScript | SSR for SEO, largest hiring pool, single codebase toward PWA later. Already scaffolded. |
| **Backend (gateway)** | Node 20 + Fastify + TypeScript | Thin I/O-bound layer; same language as frontend; zod-validated config. Already scaffolded. |
| **Backend (domain + AI)** | Python 3.12 + FastAPI | AI/ML ecosystem lives in Python; this is where product complexity is. Two-language stack is a deliberate trade. |
| **AI orchestration** | Temporal (workflows) + in-house LLM Gateway (`libs/py/llm_gateway`) | Temporal gives durable, resumable, per-activity-retryable pipelines ("never silently drop a job"). The gateway gives model routing by task (cheap model for flashcards, strong model for grounded chat), provider fallback, and per-call cost accounting. No LangChain — thin, typed, inspectable calls beat framework indirection for a grounding-critical product. |
| **LLM** | Claude (Anthropic) primary; second provider wired as fallback in the gateway | Strong instruction-following for "cite or decline"; long context for source-grounded work. |
| **Database** | PostgreSQL 16 (managed: RDS/Neon) | One relational system of record; JSONB for flexible metadata; partitioning for append-only tables. |
| **Vector database** | pgvector (HNSW, cosine, 1024-dim) inside the same Postgres | One data store pre-PMF. Migration trigger to Qdrant/Pinecone: ~5–10M embeddings or p95 retrieval latency degradation. Postgres stays system-of-record for chunk text either way. |
| **Embeddings** | Voyage AI (1024-dim) | Managed, strong retrieval quality; revisit self-hosting only at high volume. |
| **Authentication** | Clerk | Prebuilt UI + social login now; enterprise SSO/SAML later without re-architecture. Internal `users` table anchors all FKs. |
| **Background workers** | Python + Temporal activities on Fargate, scale on backlog depth | Stateless executors; Temporal holds the state; crash-resume per activity, not per pipeline. |
| **Queue / events** | Temporal for pipeline orchestration; SQS/SNS for cross-module fan-out events (`source.ready`, `review.due`, `quota.warning`) | Two mechanisms on purpose: deterministic stateful workflow ≠ loose pub/sub. Kafka deferred until replay/stream-processing is a real need. |
| **Storage** | S3 (raw PDFs/uploads, exports); lifecycle to infrequent-access after processing | Raw media is rarely re-read once derived artifacts exist — direct cost lever. |
| **Video processing** | No video re-encoding in MVP. `yt-dlp`/YouTube APIs for metadata + captions; `ffmpeg` (containerized activity) audio-extraction only, for the ASR fallback path | We need text, not transcoded video. Embedding the YouTube player (iframe API) handles playback + timestamp deep-links with zero media serving cost. |
| **Speech recognition** | Tiered: official captions → YouTube auto-captions → Deepgram (or hosted Whisper large-v3) ASR fallback, timestamps + confidence preserved | Locked PRD decision. Commercial API over self-hosted GPU because ASR is the *minority* path. |
| **Image generation** | Provider-agnostic `ImageGenerator` interface in the gateway; first implementation = a hosted image API (e.g. gpt-image / Imagen via API). **Phase 2 feature** — interface defined now so pipeline slots exist, no MVP implementation | Visual explanations are in the locked value prop but sequenced after the core loop (PRD §16.3). Generated images are illustrative, never cited as source content. |
| **Diagram rendering** | LLM generates **Mermaid** (concept maps, flowcharts) validated by a render check; client renders with mermaid.js; export rasterizes server-side (headless render activity) | Text-based diagrams are LLM-native, versionable, verifiable (parse = validity check), and cheap — the right default before pixel-based generation. |
| **Deployment** | Docker → AWS Fargate (api/workers), Vercel (web), Terraform IaC, GitHub Actions CI/CD, single region (us-east-1), dev/staging/prod | Containers without cluster ops; K8s only if multi-cloud or scheduling needs force it. |
| **Observability** | OpenTelemetry → Grafana/Prometheus; Langfuse for LLM traces incl. grounding-failure rate | Grounding-failure rate is a first-class alerting metric, not a log line. |

---

## 3. Repository Structure

Already scaffolded; this is the canonical layout every new file must fit:

```
/
├── apps/
│   ├── web/                          # Next.js frontend
│   │   ├── src/app/                  # routes (App Router)
│   │   ├── src/components/           # shared UI components
│   │   ├── src/lib/                  # API client (generated from BFF OpenAPI), hooks
│   │   └── tests/
│   └── bff/                          # Fastify gateway
│       ├── src/routes/               # one file per backend module proxied
│       ├── src/middleware/           # auth, rate-limit, error mapping
│       ├── src/{config,logger,server,index}.ts
│       └── tests/
├── services/
│   └── core_api/                     # FastAPI modular monolith
│       ├── src/core_api/
│       │   ├── main.py               # app factory; registers module routers
│       │   ├── config.py
│       │   └── modules/
│       │       ├── identity/         # each module: router.py, service.py,
│       │       ├── billing/          #   repository.py, schemas.py (DTOs),
│       │       ├── workspace/        #   models.py (rows), events.py, tests/
│       │       ├── ingestion/
│       │       ├── generation/       # read surface only (writes happen in worker)
│       │       ├── retrieval/
│       │       ├── review/
│       │       ├── quiz/
│       │       └── notification/
│       └── tests/                    # cross-module/API-level tests
├── workers/
│   └── ingestion_pipeline/
│       ├── src/ingestion_pipeline/
│       │   ├── worker.py             # Temporal worker bootstrap
│       │   ├── workflows/ingestion_workflow.py
│       │   └── activities/           # fetch_extraction, transcription_asr,
│       │                             #   chunking_embedding, generation,
│       │                             #   diagram_generation, verification
│       └── tests/
├── libs/py/                          # shared Python (uv workspace members)
│   ├── common/                       # settings base, structlog logging, error types
│   ├── db/                           # session factory + Alembic migrations (single source of schema truth)
│   │   └── migrations/versions/
│   ├── llm_gateway/                  # provider abstraction, routing, cost accounting
│   └── citation_verification/        # grounding check, shared by worker + retrieval
├── packages/ts/                      # shared TypeScript (pnpm workspace)
│   ├── common/                       # ApiError, Result, Paginated
│   └── types/                        # branded IDs + DTO types shared web↔bff
├── infra/
│   ├── docker/                       # one Dockerfile per deployable
│   └── terraform/                    # VPC, RDS, Redis, SQS, Fargate, S3
├── .github/workflows/ci.yml
├── docker-compose.yml                # local: postgres+pgvector, redis, temporal(+UI), all apps
├── Makefile                          # up/down, install, lint, format, test, migrate, seed
└── {PRD,BLUEPRINT}.md
```

---

## 4. Service Breakdown

Each "service" is an independently implementable, testable module with a hard boundary. Deployment groups them (per §1), but no module reaches into another's tables or internals — cross-module calls go through the module's Python public interface or an event.

### 4.1 Database Schema & Migration Module (`libs/py/db`)
- **Purpose:** Single source of schema truth; versioned Alembic migrations implementing §5.
- **Responsibilities:** DDL migrations (raw SQL, so every constraint/index/partition lands exactly as designed), seed data (`plans`), monthly-partition creation helper, schema-verification command.
- **Dependencies:** none (Postgres 16 + extensions: `pgcrypto`, `citext`, `pg_trgm`, `vector`).
- **Public API:** CLI (`db-tools migrate|seed|verify`), not HTTP.
- **Tables:** owns definitions of all tables; owns data of none.
- **External integrations:** managed Postgres.
- **Events:** none.
- **Inputs:** `DATABASE_URL`. **Outputs:** migrated, seeded schema.
- **DoD:** up/down reversible on clean DB; every CHECK/UNIQUE/FK constraint has a test proving it rejects its bad case; seeds idempotent; wired into CI and Makefile.

### 4.2 LLM Gateway (`libs/py/llm_gateway`)
- **Purpose:** The only door to any LLM/embedding/image provider.
- **Responsibilities:** task-based model routing, provider fallback, token/cost accounting emitted as `usage_events` + Langfuse traces, typed `generate()` / `embed()` / `generate_image()` interfaces.
- **Dependencies:** `common` (logging).
- **Public API:** in-process typed interface (no HTTP).
- **External integrations:** Anthropic, fallback LLM, Voyage, image provider (Phase 2).
- **Inputs:** prompt + context chunks + task_type. **Outputs:** `GenerationResult{content, citations, tokens, cost, model}`.
- **DoD:** fallback triggers on simulated provider failure; recorded-fixture mode so no other test suite needs live API keys; cost accounting matches provider-reported usage.

### 4.3 Citation Verification (`libs/py/citation_verification`)
- **Purpose:** Architectural enforcement of cite-or-decline; the highest-correctness-priority module in the system.
- **Responsibilities:** `verify(claim, cited_chunk_ids) → {grounded, reason}` via programmatic span-matching first, cheap LLM check as escalation; verification metrics (false-pass / false-fail rates) exported.
- **Dependencies:** `llm_gateway`, read access to `chunks`.
- **Events:** none. Callers persist the `grounded` flag on their own rows.
- **DoD:** adversarial fixture suite (supported / partially supported / hallucinated / wrong-chunk / nonexistent-chunk claims); measured false-positive & false-negative rates tracked as metrics, not just pass/fail.

### 4.4 Identity & User (`core_api/modules/identity`)
- **Purpose:** Internal system-of-record for users, synced from Clerk.
- **Responsibilities:** webhook-driven user create/update/delete; profile read/update; default plan + default workspace creation on signup.
- **Dependencies:** db, Clerk webhook verification.
- **Public API:** `POST /internal/webhooks/auth`, `GET/PATCH /v1/me`.
- **Tables:** `users`.
- **Events published:** `user.created`.
- **DoD:** webhook idempotency proven under duplicate delivery; default plan assigned; soft-delete honored.

### 4.5 Billing & Entitlement (`core_api/modules/billing`)
- **Purpose:** Plans, subscriptions, and **usage-metered** quota enforcement (minutes/pages, not item counts).
- **Responsibilities:** Stripe subscription sync; quota-check interface used by ingestion; usage-event recording; quota-warning emission.
- **Dependencies:** identity, db, Stripe.
- **Public API:** `GET /v1/billing/plan`, `POST /v1/billing/checkout-session`, `POST /internal/webhooks/stripe`; in-process `check_quota()`, `record_usage()`.
- **Tables:** `plans`, `subscriptions`, `usage_events`.
- **Events consumed:** `user.created` (attach free plan). **Published:** `quota.warning`, `quota.exceeded`.
- **DoD:** quota math correct at exact boundaries; one-live-subscription invariant holds under concurrent webhooks; Stripe webhooks idempotent.

### 4.6 Workspace & Library (`core_api/modules/workspace`)
- **Purpose:** Organization layer — workspaces, folders, tags, cross-resource search.
- **Dependencies:** identity.
- **Public API:** `GET/POST /v1/workspaces`, folder/tag CRUD, `GET /v1/search`, `GET /v1/sources` (list/filter).
- **Tables:** `workspaces`, `folders`, `tags`, `source_item_tags` (reads `source_items`).
- **DoD:** folder-delete unfiles (not deletes) contents; tag uniqueness per workspace; trigram search relevant on fixtures; soft-delete filtering verified.

### 4.7 Ingestion Intake (`core_api/modules/ingestion`)
- **Purpose:** Front door for adding content; owns `source_items` lifecycle.
- **Responsibilities:** URL/PDF validation, quota check, S3 upload handling, Temporal workflow start, status reads, soft-delete + hard purge (cascade + S3 object deletion).
- **Dependencies:** workspace, billing, Temporal client, S3.
- **Public API:** `POST /v1/sources`, `GET /v1/sources/{id}`, `DELETE /v1/sources/{id}`, `POST /v1/sources/{id}/purge`.
- **Tables:** `source_items`.
- **Events published:** none directly (workflow completion emits `source.ready` / `source.failed`).
- **DoD:** malformed input rejected pre-row-creation; quota-exceeded returns a clear error; purge provably removes DB rows + S3 object; duplicate-URL handling defined.

### 4.8 Ingestion Pipeline Worker (`workers/ingestion_pipeline`)
- **Purpose:** The durable AI pipeline (activities 4.8a–e under one Temporal workflow).
- **Activities:** (a) fetch/extraction — captions tier 1→2, PDF text-layer, OCR flag; (b) transcription/ASR + OCR — Deepgram/Whisper with timestamps+confidence; (c) chunk + embed — anchor-preserving semantic chunks → Voyage → pgvector upsert; (d) generation — summaries (3 depths), key terms, flashcards, quiz questions, Mermaid diagrams; (e) verification — every artifact through citation_verification; regenerate-or-drop on failure.
- **Dependencies:** db, llm_gateway, citation_verification, S3, ASR provider, Temporal.
- **Tables written:** `source_items` (status/tier/confidence), `chunks`, `summaries`, `key_terms`, `flashcards`, `quiz_questions`, `diagrams`, `usage_events`.
- **Events published:** `source.ready`, `source.failed`.
- **Inputs:** `source_item_id`. **Outputs:** fully populated workspace artifacts, status `ready` or `failed` + user-visible error.
- **DoD:** workflow replay-deterministic; mid-pipeline crash resumes at the failed activity; permanent provider failure surfaces as `failed` with message (never a hang); inter-stage contracts fixture-tested so activities were built in parallel.

### 4.9 Generation Read Surface (`core_api/modules/generation`)
- **Purpose:** Serve generated artifacts.
- **Public API:** `GET /v1/sources/{id}/{summary|key-terms|flashcards|quiz-questions|diagrams}`.
- **Tables:** reads `summaries`, `key_terms`, `flashcards`, `quiz_questions`, `diagrams`.
- **DoD:** latest-version resolution correct; 404 vs "still processing" distinguished.

### 4.10 Retrieval / RAG Chat (`core_api/modules/retrieval`)
- **Purpose:** Grounded Q&A against one source.
- **Responsibilities:** scoped pgvector search, prompt assembly, gateway call, mandatory verification, Redis answer cache, decline path.
- **Public API:** `POST /v1/sources/{id}/chat`, `GET /v1/sources/{id}/chat/sessions`, `GET /v1/chat/sessions/{id}/messages`.
- **Tables:** `chat_sessions`, `chat_messages`; reads `chunks`.
- **DoD:** the no-supporting-chunk case returns a decline (the single most important test in the product); retrieval never leaks chunks across sources; cache invalidates on source edit/delete; every returned citation resolves to an actually-retrieved chunk.

### 4.11 Spaced Repetition (`core_api/modules/review`)
- **Purpose:** SM-2 scheduling, review queue, mastery stats — the retention core.
- **Public API:** `GET /v1/review/queue`, `POST /v1/review/{flashcard_id}/grade`, `GET /v1/review/stats`.
- **Tables:** `review_schedules`, `review_events`.
- **Events consumed:** `source.ready` (create schedules for new cards). **Published:** `review.due` (scheduled job).
- **DoD:** SM-2 verified against reference input/output vectors (ease floor 1.30); due-boundary correctness; concurrent grading safe (row lock); partition writes land correctly.

### 4.12 Quiz Attempts (`core_api/modules/quiz`)
- **Purpose:** One-shot graded assessment (distinct from SRS).
- **Public API:** `POST /v1/sources/{id}/quiz/attempts`, `POST /v1/quiz/attempts/{id}/answers`, `POST /v1/quiz/attempts/{id}/complete`.
- **Tables:** `quiz_attempts`, `quiz_attempt_answers`.
- **External:** llm_gateway (short-answer grading only).
- **DoD:** MCQ grading deterministic; short-answer grading meets an agreement threshold on a labeled fixture set; no double-answering; aggregate score always consistent with row data.

### 4.13 Notification (`core_api/modules/notification`)
- **Purpose:** Tell users when async things happen.
- **Events consumed:** `source.ready`, `source.failed`, `review.due`, `quota.warning`.
- **Public API:** `GET /v1/notifications`, `POST /v1/notifications/{id}/read`.
- **Tables:** `notifications`.
- **DoD:** duplicate event delivery doesn't duplicate notifications; unread count correct under partial index.

### 4.14 Export (inside `workspace` module)
- **Purpose:** Markdown study-guide export (MVP), Anki/Notion later.
- **Public API:** `GET /v1/sources/{id}/export?format=markdown`.
- **DoD:** correct document with graceful handling of absent optional sections.

### 4.15 BFF / API Gateway (`apps/bff`)
- **Purpose:** The only thing the browser talks to.
- **Responsibilities:** Clerk session validation, plan-tier rate limiting, routing/aggregation (dashboard fan-out), error shaping, OpenAPI publication for the frontend client.
- **Dependencies:** contracts of all modules above — developed in parallel against stubs from day one.
- **DoD:** contract tests against core_api's OpenAPI spec; auth/quota errors shaped consistently; golden-path e2e once real backends land.

### 4.16 Web App (`apps/web`)
- **Purpose:** The product surface.
- **Responsibilities:** submit/library/summary/chat/flashcards/quiz/review/dashboard UIs; **active-recall gating (attempt-before-reveal + confidence rating) is a non-negotiable UX requirement**, not polish; Mermaid rendering; YouTube iframe with timestamp deep-links from citations.
- **DoD:** component tests on mocked API; dedicated tests for the active-recall flow; e2e golden path: submit → process → summary → chat with citation click-through → flashcard review → quiz.

---

## 5. Database Design

Full DDL rationale lives in DATABASE.md; this is the implementation contract. **23 tables.**

### Tables & relationships

| Table | Key relationships (→ = FK) | Notes |
|---|---|---|
| `plans` | — | seeded lookup: free/pro/team; NULL quota = unlimited |
| `users` | → plans (RESTRICT) | UUID PK; `auth_provider_id` unique; CITEXT email; soft-delete |
| `subscriptions` | → users (CASCADE), plans | partial-unique: one live subscription per user |
| `workspaces` | → users (CASCADE) | first-class entity so Phase-3 sharing is a join table, not a migration |
| `folders` | → workspaces (CASCADE), self (CASCADE) | `CHECK (id <> parent_id)`; soft-delete |
| `tags` | → workspaces (CASCADE) | unique (workspace_id, name) |
| `source_items` | → workspaces (CASCADE), folders (SET NULL) | status/ingestion_tier/extraction_confidence CHECKs; cross-field media CHECK; soft-delete |
| `source_item_tags` | → source_items, tags (both CASCADE) | composite PK |
| `chunks` | → source_items (CASCADE) | **BIGINT identity PK** (high-volume, internal); `vector(1024)`; anchor CHECK (time-range or page); unique (source_item_id, chunk_index) |
| `summaries` | → source_items (CASCADE) | unique (source_item_id, depth, version); `grounded` flag |
| `key_terms` | → source_items (CASCADE), chunks (SET NULL) | |
| `flashcards` | → source_items (CASCADE), chunks (SET NULL) | soft-delete |
| `quiz_questions` | → source_items (CASCADE), chunks (SET NULL) | mcq-must-have-options CHECK; soft-delete |
| `diagrams` | → source_items (CASCADE) | `kind` CHECK ('concept_map','flowchart','timeline'); `mermaid_source TEXT`; `grounded` flag; version like summaries |
| `review_schedules` | → users, flashcards (CASCADE) | ease ≥ 1.30, interval ≥ 0; unique (user_id, flashcard_id) |
| `review_events` | → review_schedules, users, flashcards (CASCADE) | **partitioned monthly** (reviewed_at); grade 0–5 |
| `quiz_attempts` | → users, source_items (CASCADE) | |
| `quiz_attempt_answers` | → quiz_attempts, quiz_questions (CASCADE) | unique (attempt, question) |
| `chat_sessions` | → users, source_items (CASCADE) | |
| `chat_messages` | → chat_sessions (CASCADE) | **partitioned monthly**; `cited_chunk_ids BIGINT[]`, `grounded BOOLEAN` — grounding is auditable per message |
| `usage_events` | → users (CASCADE), source_items (SET NULL) | **partitioned monthly**; event_type CHECK (video_minutes, pdf_pages, asr_minutes, llm_tokens) |
| `notifications` | → users (CASCADE) | type CHECK; `read_at` |
| `audit_log` | actor nullable | **partitioned monthly**; generic action/entity/metadata — survives the rows it describes |

### Indexes (rules + the ones that matter)

- Every FK gets a supporting index (Postgres doesn't auto-create them).
- Every routine soft-delete filter gets a **partial index** `WHERE deleted_at IS NULL`.
- `chunks`: HNSW (`vector_cosine_ops`) for ANN; GIN trigram on content for keyword search; B-tree on source_item_id.
- `source_items`: partial status index for in-flight polling; GIN trigram on title.
- `review_schedules (user_id, due_at)` for the due-queue; `usage_events (user_id, occurred_at)` for quota windows; `notifications` partial on unread.

### Constraints

All enumerations, ranges, cross-field invariants (media fields, chunk anchors, MCQ options), and uniqueness rules are **database-enforced CHECK/UNIQUE constraints**, tested in the migration test suite — application validation is a UX layer on top, never the only line of defense.

### Soft delete + purge

`deleted_at` on user-managed tables (users, workspaces, folders, source_items, flashcards, quiz_questions) = undo window. Hard purge = real `DELETE` + `ON DELETE CASCADE` + S3 object removal = the compliance guarantee ("fully delete all derived artifacts").

### Future scalability

Committed triggers, not vague intentions: hash-partition `chunks` by source_item_id when latency degrades; dedicated vector DB at ~5–10M embeddings; read replica when dashboards contend with OLTP; `workspace_members` join table when collaboration ships; partition detach-to-S3 once a retention policy exists.

---

## 6. API Overview

**Identity** — `POST /internal/webhooks/auth` · `GET /v1/me` · `PATCH /v1/me`
**Billing** — `GET /v1/billing/plan` · `POST /v1/billing/checkout-session` · `POST /internal/webhooks/stripe`
**Workspace/Library** — `GET|POST /v1/workspaces` · `GET|POST|PATCH|DELETE /v1/folders` · `GET|POST|DELETE /v1/tags` · `GET /v1/search` · `GET /v1/sources` · `GET /v1/sources/{id}/export`
**Ingestion** — `POST /v1/sources` · `GET /v1/sources/{id}` · `DELETE /v1/sources/{id}` · `POST /v1/sources/{id}/purge`
**Generation (reads)** — `GET /v1/sources/{id}/summary` · `/key-terms` · `/flashcards` · `/quiz-questions` · `/diagrams`
**Retrieval/Chat** — `POST /v1/sources/{id}/chat` · `GET /v1/sources/{id}/chat/sessions` · `GET /v1/chat/sessions/{id}/messages`
**Review** — `GET /v1/review/queue` · `POST /v1/review/{flashcard_id}/grade` · `GET /v1/review/stats`
**Quiz** — `POST /v1/sources/{id}/quiz/attempts` · `POST /v1/quiz/attempts/{id}/answers` · `POST /v1/quiz/attempts/{id}/complete`
**Notifications** — `GET /v1/notifications` · `POST /v1/notifications/{id}/read`

All public routes are consumed via the BFF, which mirrors this surface 1:1 plus aggregate endpoints (`GET /v1/dashboard`).

---

## 7. AI Processing Pipeline

One durable Temporal workflow per source; every step is a separately retryable activity; every step's output contract is fixture-tested.

1. **Ingestion** — intake validates (URL shape / PDF mime+size), checks quota (minutes/pages), creates `source_items(pending)`, uploads PDF to S3, starts workflow. Status transitions: `pending → processing → ready|failed`, always user-visible with an error message on failure.

2. **Transcript extraction (tiered — locked decision)** —
   - *YouTube:* official captions (tier `official_caption`, high confidence) → auto-captions (`auto_caption`, medium, tagged) → audio extraction via ffmpeg + ASR (`asr`, per-segment timestamps + confidence).
   - *PDF:* text layer (`text_layer`) → OCR on low text density (`ocr`, confidence recorded).
   - Tier + confidence stored on `source_items` and carried onto every chunk; low-confidence segments can be down-weighted in retrieval and flagged in UI.

3. **Chunking** — semantic chunking that **never splits across an anchor** (timestamp range or page number); anchors are what make citations clickable. Target ~300–500 tokens with overlap; `(source_item_id, chunk_index)` unique for idempotent retries.

4. **Embeddings** — Voyage 1024-dim per chunk, upserted into `chunks.embedding`; usage recorded to `usage_events`.

5. **Summarization** — three depths (short/detailed/outline) generated from chunks (map-reduce over sections for long sources); each summary claim carries chunk citations; versioned rows.

6. **Diagram generation** — LLM produces Mermaid (concept map of key terms; flowchart for procedural content) from chunks; validity gate = successful Mermaid parse; grounding gate = node/edge labels must trace to chunks. Stored as `diagrams.mermaid_source`, rendered client-side.

7. **Image generation (Phase 2)** — illustrative images for key concepts via the gateway's `ImageGenerator` interface; slot exists in the workflow; explicitly labeled AI-illustration in UI, never treated as source-grounded content. Not built in MVP.

8. **Quiz generation** — MCQ (options JSONB, exactly one correct) + short-answer, each citing its source chunk.

9. **Flashcards** — Q/A pairs citing source chunks; on `source.ready` the review module creates SM-2 schedules. The UI enforces attempt-before-reveal.

10. **Verification (gate for 5, 6, 8, 9)** — every artifact through `citation_verification`: programmatic span-match first, LLM check on ambiguity. Fail → regenerate (bounded retries) → drop. Nothing ungrounded is ever persisted as visible content. Grounding-failure rate is monitored + alerted.

11. **Semantic search** — interactive, not pipeline: chat retrieval = pgvector cosine top-k scoped to one source; library search = trigram (title+content) + optional vector hybrid across the user's workspace. Answers cache in Redis keyed on (question-hash, source, model-version); invalidated on source change.

---

## 8. Implementation Order

Same number = parallel tracks. Dependencies only flow forward; contracts (OpenAPI, activity interfaces, event schemas) are frozen at each step's start so the next step can begin against stubs.

| # | Deliverable | Unblocks |
|---|---|---|
| 1 | **Database Schema & Migration Module** (all migrations, seeds, constraint tests) | everything |
| 2a | **LLM Gateway** (with fixture/recorded mode) | 5, 7, 8 |
| 2b | **Auth integration** (Clerk middleware + webhook verification) | 3 |
| 2c | **Observability wiring** (OTel + Langfuse in `common`) | all |
| 3a | **Identity module** | 3b, 4 |
| 3b | **Billing & Entitlement** (quota engine first, Stripe sync second) | 6 |
| 4 | **Workspace & Library** | 6 |
| 5 | **Citation Verification** (adversarial suite before integration) | 7, 8 |
| 6 | **Ingestion Intake** (+ S3 + workflow start) | 7 |
| 7 | **Ingestion Pipeline Worker** — activities in parallel against fixed inter-stage contracts: fetch/extraction ∥ ASR/OCR ∥ chunk+embed, then generation + verification wiring, then the workflow tying them together | 8, 9 |
| 8 | **Retrieval/Chat** ∥ **Review (SM-2)** ∥ **Quiz** — mutually independent | 10 |
| 9 | **Generation read surface** ∥ **Notification** ∥ **Export** | 10 |
| 10 | **BFF full wiring** (started at step 2 against stubs; real integration here) | 11 |
| 11 | **Web app full wiring** (started at step 2 against mocks; golden-path e2e here) | launch |
| 12 | Phase 2 slots: image generation, article/podcast adapters, browser extension | — |

**Critical path:** 1 → 3a → 4 → 6 → 7 → 8 → 10 → 11. Billing, BFF, web, notifications, export are all deliberately off it.

---

## 9. Architecture Rules

Binding for every PR; deviations require a written note in the PR description.

1. **Module boundaries are law.** A module touches only its own tables. Cross-module needs go through the owning module's public interface or an event — never a foreign table import. This is what keeps later extraction free.
2. **Clean architecture per module:** `router` (HTTP, thin) → `service` (business logic) → `repository` (all SQL). No SQL in services, no business logic in routers, no HTTP types below routers.
3. **Repository pattern, hand-written SQL through the shared session factory.** Schema truth lives in migrations, not ORM class definitions.
4. **Dependency injection everywhere** (FastAPI `Depends` / constructor injection): services receive repositories and gateways as interfaces; tests substitute fakes without monkeypatching.
5. **Single responsibility & SOLID** — a class/function that needs "and" in its description gets split.
6. **All AI calls go through the LLM Gateway.** No module imports a provider SDK. No exceptions — this is where cost accounting, fallback, and model routing live.
7. **Nothing AI-generated reaches a user or the database as visible content without passing citation verification.** The decline path is a feature, not an error.
8. **Async by default for anything > ~2s** — long work is a Temporal workflow with user-visible status; API requests never block on pipelines.
9. **Events for fan-out, workflows for orchestration.** Deterministic multi-step processes = Temporal; "others may care" notifications = SQS/SNS with versioned, documented event schemas. Consumers must be idempotent.
10. **Strict typing:** TypeScript `strict` everywhere; Python fully type-hinted, mypy/pyright clean in CI. DTOs (Pydantic/zod) at every boundary; internal types never leak into API responses.
11. **Consistent error handling:** typed domain errors (`NotFoundError`, `QuotaExceededError`, …) from `common`/`packages/ts/common`; one exception→HTTP mapping at the router/BFF edge; no bare `except`/`catch`; failures are surfaced, never swallowed.
12. **Consistent logging & tracing:** structured JSON (structlog/pino) only; every request carries a trace ID end-to-end (web → bff → core_api → worker); every LLM call traced in Langfuse with cost. No `print`/`console.log` in committed code.
13. **No duplicated business logic.** Second occurrence = extract to the module that owns it or to `libs/`/`packages/`. Quota math lives only in billing; SM-2 only in review; grounding only in citation_verification.
14. **Config is typed and validated at startup** (pydantic-settings / zod). No raw env access in business code. Fail fast on bad config.
15. **Idempotency for every retryable operation:** webhooks (event-ID dedup), Temporal activities (upsert semantics, e.g. chunk unique keys), event consumers.
16. **Database constraints are the last line of defense** — every invariant that can be a CHECK/UNIQUE/FK is one, with a test proving it fires.
17. **Tests are part of Definition of Done, not a follow-up:** unit tests per module, constraint tests per migration, contract tests between BFF and core_api, adversarial suite for verification, e2e golden path. CI green = mergeable; no skipped-test merges.
18. **Soft-delete reads are filtered by default** (partial indexes + repository-level filters); purge paths must delete derived S3 objects, not just rows.
19. **Feature flags for risky behavior changes** (verification logic, model routing) so they can be disabled without a deploy.
20. **Cost is a feature:** every provider call records usage; per-item processing cost is a dashboard metric with an alert threshold — the free tier's economics depend on it.

---

*Begin with §8 step 1. The migration module's partial implementation already on disk (Alembic scaffolding + revisions 0001–0004) conforms to this blueprint; complete revisions 0005–0007 (retention/assessment, chat, operations + `diagrams`), seeds, verify command, and the test suite next.*
