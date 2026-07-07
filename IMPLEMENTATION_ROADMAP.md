# AI Learning Companion — Implementation Roadmap

**Status:** Draft v0.1 — implements PRD.md, ARCHITECTURE.md, DATABASE.md
**Last updated:** 2026-07-07

---

## How to Read This Roadmap

ARCHITECTURE.md deliberately recommended a small number of deployables over a full microservices mesh, to avoid operational overhead a founding-stage team doesn't need. The breakdown below is **not** a claim that all 21 items ship as 21 separate running processes — several will be co-deployed (e.g., as modules inside one core API service and one worker pool per ARCHITECTURE.md Section 1). What each item *does* guarantee is a **clean module boundary**: its own responsibilities, its own database tables (touched only through its own interface, not reached into by other modules), its own test suite, and its own API contract — so it can be pulled out into an independently deployed service later with no rewrite, and so different people can build different modules in parallel right now without stepping on each other.

Each entry lists **Purpose, Responsibilities, Dependencies, APIs Exposed, Database Tables Used, External Integrations, Tests Required.** Services are grouped into dependency tiers, ordered lowest-dependency to highest. A flattened, numbered build order (with explicit parallel tracks) is at the end.

**The key parallelization technique used throughout:** wherever one module's output is another's input (e.g., the ingestion pipeline stages, or the BFF depending on every backend service), define the data/API contract first, then build both sides against that contract with fixtures/mocks. Integration happens once both sides exist; development does not wait for it.

---

## Tier 0 — Foundational Modules (no internal dependencies)

### 1. Database Schema & Migration Module

- **Purpose:** Single source of truth for the schema defined in DATABASE.md; everything else depends on this existing before it can persist anything.
- **Responsibilities:** Migration tooling setup (e.g., Sqitch/Flyway/node-pg-migrate), the full DDL from DATABASE.md as versioned migrations, seed data (the `plans` table's free/pro/team rows), a repeatable local/staging/prod provisioning path.
- **Dependencies:** None internal. Requires a provisioned PostgreSQL 16+ instance with `pgvector`, `pgcrypto`, `citext`, `pg_trgm` available.
- **APIs Exposed:** None (not a runtime service) — a CLI/CI step.
- **Database Tables Used:** All 22 tables (owns their definitions, not their data).
- **External Integrations:** Managed Postgres provider (RDS/Neon/Supabase).
- **Tests Required:** Migration up/down reversibility on a clean database; constraint tests (every CHECK/UNIQUE/FK from DATABASE.md actually rejects the bad case it's meant to reject); seed data idempotency (running seeds twice doesn't duplicate rows).

### 2. Observability & Telemetry Module

- **Purpose:** Shared instrumentation every other service imports — traces, metrics, structured logging, and the audit-log write helper — so instrumentation is consistent from the first service built, not bolted on later.
- **Responsibilities:** OpenTelemetry SDK wrapper (trace/span helpers, standard attributes: user_id, plan_tier, source_item_id), structured logger, the shared `audit_log` write helper (Section 9 of DATABASE.md — cross-cutting, not owned by one domain service), Langfuse client wrapper for LLM call tracing.
- **Dependencies:** None internal.
- **APIs Exposed:** None (internal library, imported by every other service).
- **Database Tables Used:** `audit_log` (write-only helper used by any service performing an audited action).
- **External Integrations:** OpenTelemetry Collector → Grafana/Prometheus; Langfuse.
- **Tests Required:** Unit tests confirming spans/attributes are emitted correctly; a test double ("fake collector") other services' test suites can import to assert they emitted the expected trace/audit events without needing real infra.

### 3. Auth Integration Module

- **Purpose:** Wraps the managed auth provider (Clerk) so every other service validates sessions the same way, once.
- **Responsibilities:** Session token verification, middleware that extracts `(user_id, plan_tier)` from a validated request, webhook signature verification for auth-provider events (`user.created`, `user.updated`, `user.deleted`).
- **Dependencies:** None internal.
- **APIs Exposed:** None as a standalone service — exposed as middleware/SDK consumed by the BFF and any service that needs to authenticate a request directly.
- **Database Tables Used:** None directly (consumers write to `users`).
- **External Integrations:** Clerk (or Auth0) API and webhooks.
- **Tests Required:** Token validation against valid/expired/tampered tokens; webhook signature verification against valid/invalid signatures; a mock auth server other services' integration tests can run against instead of hitting Clerk directly.

### 4. LLM Gateway Module

- **Purpose:** The single choke point for every LLM call in the system — every generation and chat request routes through this, never directly to a provider SDK.
- **Responsibilities:** Provider abstraction (Claude primary, fallback provider secondary), model routing by task (cheap/fast model for flashcard/quiz drafting, stronger model for grounded chat), per-request token/cost accounting emitted to the Observability module, retry/fallback on provider error.
- **Dependencies:** Observability & Telemetry Module (for cost/trace emission).
- **APIs Exposed:** Internal SDK/interface: `generate(prompt, context, task_type) -> {content, citations, tokens, cost}`. No public HTTP API — consumed in-process or via internal RPC by Generation, Retrieval, and Citation Verification.
- **Database Tables Used:** None directly (cost data flows to `usage_events`, written by the calling service).
- **External Integrations:** Anthropic Claude API, fallback LLM provider.
- **Tests Required:** Provider fallback triggers correctly on simulated primary-provider failure; cost/token accounting matches provider-reported usage; contract tests against a recorded/mocked provider response fixture (so downstream services never need live API calls in their own test suites).

---

## Tier 1 — Identity & Entitlement (depend on Tier 0 only)

### 5. Identity & User Service

- **Purpose:** The internal system-of-record for a user, kept in sync with the auth provider.
- **Responsibilities:** Create/update local `users` row on auth-provider webhook events, expose user profile read/update, assign default plan on signup.
- **Dependencies:** Auth Integration Module, Database Schema Module.
- **APIs Exposed:** `POST /internal/webhooks/auth` (provider webhook receiver), `GET /v1/me`, `PATCH /v1/me`.
- **Database Tables Used:** `users`.
- **External Integrations:** Clerk/Auth0 webhooks (consumed, not called out to).
- **Tests Required:** Webhook idempotency (duplicate delivery doesn't duplicate/corrupt a user row); default plan assignment on first signup; profile update validation.

### 6. Billing & Entitlement Service

- **Purpose:** Owns plan definitions, subscription state, and — critically — usage-based quota enforcement, which is the direct implementation of the PRD's "meter by processing volume, not item count" decision.
- **Responsibilities:** Plan CRUD (admin-only), subscription lifecycle sync from Stripe webhooks, quota check API (`can this user process N more minutes/pages this period?`), usage event recording.
- **Dependencies:** Identity & User Service (a subscription needs a user to belong to), Database Schema Module.
- **APIs Exposed:** `GET /v1/billing/plan`, `POST /v1/billing/checkout-session`, `POST /internal/webhooks/stripe`, `POST /internal/usage-events` (called by Ingestion/workers to record consumption), `GET /internal/quota-check?user_id=...&type=...` (called by Ingestion Service before accepting a new job).
- **Database Tables Used:** `plans`, `subscriptions`, `usage_events`.
- **External Integrations:** Stripe (checkout, subscription webhooks).
- **Tests Required:** Quota math correctness at plan boundaries (exactly at limit, one unit over); partial-unique-index behavior (only one live subscription per user, verified under concurrent webhook delivery); Stripe webhook signature and idempotency handling; usage_event partition write correctness (Section 7 of DATABASE.md).

---

## Tier 2 — Library & Organization (depend on Tier 1)

### 7. Workspace & Library Service

- **Purpose:** The user's organizational layer — where processed sources live, get tagged/foldered, and are found again.
- **Responsibilities:** Workspace CRUD (one per user for MVP), folder CRUD (with nesting), tag CRUD and assignment, cross-resource search (title + chunk-content trigram search per DATABASE.md Section 3), listing/filtering source items for the library view.
- **Dependencies:** Identity & User Service (workspace has an owner).
- **APIs Exposed:** `GET/POST /v1/workspaces`, `GET/POST/PATCH/DELETE /v1/folders`, `GET/POST/DELETE /v1/tags`, `GET /v1/search?q=...`, `GET /v1/sources` (list/filter — reads `source_items` written by the Ingestion Intake Service).
- **Database Tables Used:** `workspaces`, `folders`, `tags`, `source_item_tags`; reads (does not own) `source_items`.
- **External Integrations:** None.
- **Tests Required:** Folder nesting and cascade-on-delete-to-null behavior (DATABASE.md Section 4: deleting a folder unfiles its contents, doesn't delete them); tag uniqueness per workspace; trigram search relevance on known fixtures; soft-delete filtering correctness (`deleted_at IS NULL` partial indexes actually exclude trashed rows).

---

## Tier 3 — Ingestion Pipeline (depend on Tier 2 for workspace linkage and quota checks)

*The four items below form a literal pipeline (each stage's output is the next stage's input), which would normally force serial development. To parallelize: fix the inter-stage data contract first (e.g., "a Fetch result is `{raw_text | audio_ref, tier, confidence}`"), then build and test each stage independently against fixtures matching that contract. Wire them together only at integration time.*

### 8. Ingestion Intake Service

- **Purpose:** The front door for adding content — the only service the client talks to when submitting a YouTube URL or uploading a PDF.
- **Responsibilities:** Input validation (valid YouTube URL / valid PDF mime-type and size), quota check against Billing & Entitlement Service, `source_items` row creation, object-storage upload handling for PDFs, workflow enqueue.
- **Dependencies:** Workspace & Library Service (needs a workspace/folder to attach to), Billing & Entitlement Service (quota check), Database Schema Module.
- **APIs Exposed:** `POST /v1/sources` (create from URL or trigger upload), `GET /v1/sources/{id}` (status polling), `DELETE /v1/sources/{id}` (soft delete), `POST /v1/sources/{id}/purge` (hard delete, cascades per DATABASE.md Section 4).
- **Database Tables Used:** `source_items` (owns lifecycle/status).
- **External Integrations:** S3/object storage (PDF upload), SQS/SNS or Temporal client (workflow kickoff).
- **Tests Required:** Rejects malformed URLs/oversized files before creating a row; quota-exceeded requests are rejected with a clear error, not silently queued; soft-delete then purge fully removes the row and cascades (verified against DATABASE.md's FK `ON DELETE` table); duplicate-submission handling (same YouTube URL submitted twice).

### 9. Source Fetch & Extraction Worker

- **Purpose:** Gets raw content off the source — the first real processing step.
- **Responsibilities:** For YouTube: fetch video metadata, attempt official caption retrieval, fall back to auto-caption retrieval if unavailable (tier 1→2 of the pipeline in ARCHITECTURE.md Section 6). For PDF: extract the text layer; flag low text density for OCR.
- **Dependencies:** Ingestion Intake Service (consumes its `source_items` row), Database Schema Module.
- **APIs Exposed:** No public API — a Temporal activity invoked by the Ingestion Workflow Orchestrator.
- **Database Tables Used:** `source_items` (updates `ingestion_tier`, `extraction_confidence`, `duration_seconds`/`page_count`).
- **External Integrations:** YouTube caption/metadata retrieval, PDF text-extraction library.
- **Tests Required:** Correct tier selection given fixtures for "has official captions," "has only auto captions," "has neither"; PDF text-density threshold correctly routes to OCR vs. direct use; malformed/unavailable video handled as a `failed` status with a user-visible error, not a silent hang.

### 10. Transcription/ASR Worker (incl. OCR)

- **Purpose:** Handles the two "no easy path" cases in the tiered pipeline — a captionless video and a scanned PDF.
- **Responsibilities:** Audio extraction and ASR transcription (with per-segment timestamps and confidence scores) for YouTube videos with no usable captions; OCR for scanned PDFs.
- **Dependencies:** Source Fetch & Extraction Worker (consumes its output/flag), Database Schema Module.
- **APIs Exposed:** No public API — a Temporal activity.
- **Database Tables Used:** `source_items` (updates `ingestion_tier = 'asr'` or `'ocr'`, `extraction_confidence`).
- **External Integrations:** ASR provider (Deepgram/hosted Whisper), OCR provider.
- **Tests Required:** Timestamp and confidence-score preservation through the transcript; behavior on ASR provider failure/timeout (must retry via Temporal, not fail the whole source silently); OCR accuracy on a known low-quality-scan fixture, with confidence correctly reflecting it.

### 11. Chunking & Embedding Worker

- **Purpose:** Turns raw transcript/text into the retrieval unit everything downstream depends on.
- **Responsibilities:** Semantic chunking that never splits a chunk across a timestamp/page boundary (DATABASE.md Section 2.9's anchor constraint), embedding generation, upsert into `chunks` with `pgvector` embeddings.
- **Dependencies:** Source Fetch & Extraction Worker and/or Transcription/ASR Worker (whichever produced the final text), Database Schema Module.
- **APIs Exposed:** No public API — a Temporal activity.
- **Database Tables Used:** `chunks` (owns).
- **External Integrations:** Voyage AI embeddings API.
- **Tests Required:** Chunk boundaries always respect anchor constraints (no chunk without a time-range or page number); `(source_item_id, chunk_index)` uniqueness under concurrent/retried execution; embedding dimension matches the `vector(1024)` column; re-chunking on reprocess correctly `SET NULL`s stale `source_chunk_id` references rather than orphaning them (DATABASE.md Section 4).

### 12. Ingestion Workflow Orchestrator

- **Purpose:** The durable, resumable coordination layer tying stages 9–11 (and later, generation + verification) into one pipeline — the direct implementation of the PRD's "must be resumable, never silently drop a job" requirement.
- **Responsibilities:** Temporal workflow definition encoding the full pipeline (fetch → tier decision → transcribe/OCR if needed → chunk/embed → generate → verify → ready), per-activity retry policy, status updates back to `source_items`, failure surfacing.
- **Dependencies:** All Tier 3 workers (but can be built in parallel against activity-interface stubs before real workers exist — this is the clearest case of contract-first parallel development in the whole roadmap).
- **APIs Exposed:** No public API — internal workflow, observable via Temporal's own visibility API (used by `GET /v1/sources/{id}` in the Ingestion Intake Service to report progress).
- **Database Tables Used:** None directly owned — orchestrates writes performed by the activities/workers above.
- **External Integrations:** Temporal Cloud.
- **Tests Required:** Workflow replay determinism (Temporal's own testing framework); resumption from a mid-pipeline worker crash actually continues rather than restarting from step one; a permanently failing activity (e.g., ASR provider down) surfaces as a `failed` status with a specific error rather than hanging indefinitely.

---

## Tier 4 — Grounding & Generation (depend on `chunks` existing)

### 13. Citation Verification Module

- **Purpose:** The architectural enforcement of "cite or decline" — every generated artifact and every chat answer passes through this before a user ever sees it. This is the single highest-priority module for correctness given the PRD's "hallucination is a trust-ending failure" framing.
- **Responsibilities:** Given a generated claim and the chunk(s) it claims to cite, verify the citation actually supports the claim (via a cheap LLM check or programmatic span-matching); return pass/fail with a reason.
- **Dependencies:** LLM Gateway Module, `chunks` table existing (Tier 3 output).
- **APIs Exposed:** Internal interface: `verify(claim, cited_chunk_ids) -> {grounded: bool, reason}`. Consumed by Content Generation Service and Retrieval Service — not public.
- **Database Tables Used:** Reads `chunks`; writes nothing itself (callers persist the `grounded` flag on their own rows — e.g., `summaries.grounded`, `chat_messages.grounded`).
- **External Integrations:** LLM Gateway (if using the LLM-check approach).
- **Tests Required:** This module needs the most adversarial test suite in the system — fixtures for "claim fully supported," "claim partially supported," "claim unsupported/hallucinated," "citation points to the wrong chunk," "citation ID doesn't exist." False-negative rate (wrongly failing a good citation) and false-positive rate (wrongly passing a bad one) should both be tracked as explicit metrics, not just pass/fail on a handful of examples.

### 14. Content Generation Service

- **Purpose:** Produces everything the learner actually studies — summaries, glossary terms, flashcards, quiz questions — from a processed source's chunks.
- **Responsibilities:** Multi-depth summary generation, key-term extraction, flashcard generation, quiz question generation, invoking Citation Verification on every output, regenerating or dropping ungrounded items.
- **Dependencies:** Chunking & Embedding Worker (needs `chunks`), LLM Gateway Module, Citation Verification Module.
- **APIs Exposed:** No public API for generation itself (triggered by the Ingestion Workflow Orchestrator as a pipeline stage); read APIs for generated content: `GET /v1/sources/{id}/summary`, `GET /v1/sources/{id}/key-terms`, `GET /v1/sources/{id}/flashcards`, `GET /v1/sources/{id}/quiz-questions`.
- **Database Tables Used:** `summaries`, `key_terms`, `flashcards`, `quiz_questions`.
- **External Integrations:** LLM Gateway.
- **Tests Required:** Every generated item's citation resolves to a real chunk from the same source (referential test, not just a schema constraint); regeneration-on-failed-verification actually happens rather than silently persisting an ungrounded item; summary versioning (`(source_item_id, depth, version)` uniqueness) under repeated regeneration; MCQ options always present when `question_type = 'mcq'` (DATABASE.md's cross-field CHECK, tested at the application layer too since generation is where a malformed row would originate).

---

## Tier 5 — Interactive Learning Services (depend on Tier 4 output)

*The three services below are independent of each other and can be built in parallel by separate people — none needs the others to exist, only Content Generation's output.*

### 15. Retrieval / RAG Chat Service

- **Purpose:** Lets a learner ask their source a question and get a grounded, cited answer — the PRD's core "interrogate the content" feature.
- **Responsibilities:** Vector similarity search scoped to one source, prompt assembly with retrieved chunks, LLM answer generation via the LLM Gateway, mandatory Citation Verification before returning an answer, response caching.
- **Dependencies:** Chunking & Embedding Worker (`chunks`), LLM Gateway Module, Citation Verification Module, Cache (Redis).
- **APIs Exposed:** `POST /v1/sources/{id}/chat` (ask a question), `GET /v1/sources/{id}/chat/sessions`, `GET /v1/chat/sessions/{id}/messages`.
- **Database Tables Used:** `chat_sessions`, `chat_messages`; reads `chunks`.
- **External Integrations:** LLM Gateway, Redis.
- **Tests Required:** A question with no supporting chunk returns a decline, never a fabricated answer (this is the single most important test case in the service); cache hit/miss correctness and invalidation on source edit/delete; HNSW query returns results correctly scoped to `source_item_id` (never leaks chunks from another source); citation IDs in a returned answer always resolve to chunks that were actually retrieved for that query.

### 16. Spaced Repetition Service

- **Purpose:** Owns the retention mechanic that differentiates this product from a plain summarizer — the SM-2-class scheduling algorithm and review queue.
- **Responsibilities:** Create a `review_schedules` row when a flashcard is generated, process a review grade (SM-2 update to ease factor/interval/repetitions), serve the "due today" queue, log every review attempt.
- **Dependencies:** Content Generation Service (`flashcards` must exist).
- **APIs Exposed:** `GET /v1/review/queue` (cards due now), `POST /v1/review/{flashcard_id}/grade` (submit a recall grade), `GET /v1/review/stats` (mastery/streak data for the dashboard).
- **Database Tables Used:** `review_schedules`, `review_events` (partitioned).
- **External Integrations:** None.
- **Tests Required:** SM-2 algorithm correctness against known reference input/output pairs (ease factor floor of 1.30 enforced, interval progression matches the algorithm's definition); due-queue query correctness at exact boundary times; `review_events` partition writes land in the correct monthly partition; concurrent grading of the same card doesn't corrupt `review_schedules` state (row-level locking behavior).

### 17. Quiz Attempt Service

- **Purpose:** The one-shot graded assessment mechanic, distinct from the recurring flashcard loop.
- **Responsibilities:** Start a quiz attempt, record per-question answers, grade MCQ automatically and short-answer via LLM-assisted grading, compute aggregate score.
- **Dependencies:** Content Generation Service (`quiz_questions` must exist).
- **APIs Exposed:** `POST /v1/sources/{id}/quiz/attempts` (start), `POST /v1/quiz/attempts/{id}/answers` (submit an answer), `POST /v1/quiz/attempts/{id}/complete` (finalize, compute score).
- **Database Tables Used:** `quiz_attempts`, `quiz_attempt_answers`.
- **External Integrations:** LLM Gateway (short-answer grading only).
- **Tests Required:** MCQ grading is deterministic and correct against the stored `correct_answer`; short-answer LLM grading is tested against a labeled fixture set with a defined acceptable-agreement threshold; `(quiz_attempt_id, quiz_question_id)` uniqueness prevents double-answering; score computation matches the underlying per-question correctness data (no drift between stored answers and the reported aggregate).

---

## Tier 6 — Cross-Cutting Services (depend on event/data contracts, not full implementations)

### 18. Notification Service

- **Purpose:** Tells the user when something they're waiting on happens — the PRD's "source ready" / "review due" surface.
- **Responsibilities:** Subscribe to `source.ready`, `source.failed`, `review.due`, `quota.warning` events; create `notifications` rows; dispatch in-app (and later push/email) delivery.
- **Dependencies:** Only the event *contract* (schema of each event type) — not the full implementation of whichever service emits it, which is what allows this to be built in parallel with the Ingestion pipeline and Billing service rather than after them.
- **APIs Exposed:** `GET /v1/notifications`, `POST /v1/notifications/{id}/read`.
- **Database Tables Used:** `notifications`.
- **External Integrations:** SQS/SNS (event consumption), email provider (future), push provider (future).
- **Tests Required:** Each event type produces the correct notification `type`/`payload`; duplicate event delivery doesn't duplicate notifications; unread-count query correctness under the partial index.

### 19. Export Service

- **Purpose:** Turns a processed source and its generated artifacts into a portable Markdown study guide — the PRD's MVP export requirement.
- **Responsibilities:** Assemble a source's summary, key terms, and flashcards into a single Markdown document; stream it as a download.
- **Dependencies:** Content Generation Service (needs `summaries`, `key_terms`, `flashcards` to exist) — otherwise has no coupling to anything else, making it one of the simplest, most parallelizable modules in the system.
- **APIs Exposed:** `GET /v1/sources/{id}/export?format=markdown`.
- **Database Tables Used:** Reads `summaries`, `key_terms`, `flashcards`, `source_items` (read-only, owns nothing).
- **External Integrations:** None (or object storage, if exports are persisted rather than streamed on demand).
- **Tests Required:** Output structure/formatting correctness against a fixture source; behaves correctly when optional sections (e.g., no key terms generated) are absent, rather than producing a broken document.

---

## Tier 7 — Gateway & Aggregation (depends on the API *contracts* of nearly every service above)

### 20. BFF / API Gateway Service

- **Purpose:** The single entry point the web client talks to — auth enforcement, rate limiting, request routing/aggregation.
- **Responsibilities:** Session validation (via Auth Integration Module), plan-tier rate limiting, routing requests to the correct backend service, response shaping/aggregation for client convenience (e.g., one dashboard call fanning out to Review + Billing + Workspace internally).
- **Dependencies:** Nominally *all* backend services — but should be developed starting in **Tier 1**, in parallel with everything else, against OpenAPI contracts fixed early for each service. Real wiring happens incrementally as each backend service lands; this is the second major parallelization opportunity in the roadmap (the first being the ingestion pipeline's stage contracts).
- **APIs Exposed:** The public-facing API surface — effectively a superset/reshaping of every `/v1/...` endpoint listed above.
- **Database Tables Used:** None directly (pure routing/aggregation layer).
- **External Integrations:** Cloudflare (edge), Auth provider (token validation).
- **Tests Required:** Contract tests against each backend service's OpenAPI spec (catches drift between the BFF's assumptions and a service's actual implementation early); rate-limit enforcement per plan tier; auth-failure and quota-exceeded responses are correctly shaped for the client; end-to-end smoke tests once real backends are wired.

---

## Tier 8 — Client

### 21. Web Application (Frontend)

- **Purpose:** What the user actually touches — the interactive workspace itself.
- **Responsibilities:** Source submission UI, library/folder/tag browsing, summary/chat/flashcard/quiz/review UI, active-recall gating (attempt-before-reveal — a UI behavior, not a schema concern per DATABASE.md Section 2.12), progress dashboard.
- **Dependencies:** BFF / API Gateway's contract — same parallelization principle: frontend work starts against a mocked BFF (generated from the OpenAPI spec) well before the real backend is wired end-to-end.
- **APIs Exposed:** None (consumer only).
- **Database Tables Used:** None (accesses everything via the BFF).
- **External Integrations:** Auth provider client SDK (Clerk).
- **Tests Required:** Component tests against mocked API responses; the active-recall gating flow specifically (this is a differentiating, non-negotiable UX behavior per PRD Section 16, item 4 — worth its own test coverage, not just incidental UI testing); end-to-end tests against a real staging backend for the golden path (submit → process → summary → flashcard review → chat).

---

## Numbered Implementation Order

Sequential number = build order; letters on the same number indicate items that can be built **in parallel** by different people once their listed dependencies are satisfied.

1. Database Schema & Migration Module
2. **(parallel)** 2a. Observability & Telemetry Module — 2b. Auth Integration Module — 2c. LLM Gateway Module
3. **(parallel)** 3a. Identity & User Service — 3b. Billing & Entitlement Service *(3b can start once 3a's user-creation contract is fixed, even before 3a is fully built)*
4. Workspace & Library Service
5. **(parallel)** 5a. BFF / API Gateway Service *(start against contract stubs — continues in parallel through every subsequent tier)* — 5b. Web Application *(start against mocked BFF responses — continues in parallel through every subsequent tier)*
6. Ingestion Intake Service
7. **(parallel, against a fixed inter-stage contract)** 7a. Source Fetch & Extraction Worker — 7b. Transcription/ASR Worker *(built against 7a's output contract)* — 7c. Chunking & Embedding Worker *(built against 7a/7b's output contract)*
8. Ingestion Workflow Orchestrator *(can start in parallel with step 7, against activity-interface stubs; wired to real workers once they land)*
9. **(parallel)** 9a. Citation Verification Module — 9b. Content Generation Service *(built against 9a's interface contract, wired once both exist)*
10. **(parallel)** 10a. Retrieval / RAG Chat Service — 10b. Spaced Repetition Service — 10c. Quiz Attempt Service
11. **(parallel)** 11a. Notification Service — 11b. Export Service
12. Full BFF wiring to real backends (replacing the contract stubs from step 5) + end-to-end integration testing
13. Full Web Application wiring to the real BFF (replacing mocks from step 5) + end-to-end golden-path testing

**Critical path** (the longest unavoidable serial chain, ignoring parallel tracks): 1 → 2 → 3a → 4 → 6 → 7 → 8 → 9 → 10 → 12/13. Everything not on this chain — Billing, the BFF, the frontend, Notifications, Export — is scoped specifically so it does *not* have to wait on that chain to begin.
