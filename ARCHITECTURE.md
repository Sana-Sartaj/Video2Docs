# AI Learning Companion — System Architecture Document

**Status:** Draft v0.1 — based on PRD v0.1 (approved decisions locked 2026-07-07)
**Owner:** Principal Architect
**Last updated:** 2026-07-07

This document translates the PRD's locked decisions into a concrete system design. Three constraints from the PRD drive most of the choices below, so they're worth stating up front:

1. **Student-first means cost-per-item is a first-order design constraint**, not an optimization to defer. The free tier is the primary experience for most users, so every architectural choice is evaluated against "does this keep marginal cost per processed item low."
2. **Grounding is non-negotiable.** The PRD treats a hallucinated flashcard as a trust-ending failure, not an acceptable error rate. This has to show up as an architectural component (a verification stage), not just a prompting convention.
3. **Processing must be resumable and never silently fail.** This pushes toward a durable workflow engine rather than ad-hoc queue consumers.

---

## 1. High-Level Architecture (HLD)

The system is organized into six layers: a thin client, an edge/gateway layer, a small set of core application services, an asynchronous workflow/worker layer for ingestion, an AI layer (LLM/ASR/embeddings) accessed through a gateway abstraction, and a data layer. Deliberately **not** a large microservices mesh — for a founding-stage team, a small number of well-bounded services (deployable independently but owned by the same team) gets most of the benefit of service isolation without the operational tax of 15+ deployables. This is revisited in Section 15.

```mermaid
flowchart TB
    User["User Browser"] --> CDN["Cloudflare CDN / WAF"]
    CDN --> BFF["BFF / API Gateway Service (Node.js/TS)"]

    BFF --> AuthProvider["Managed Auth Provider (Clerk)"]
    BFF --> Ingestion["Ingestion Service"]
    BFF --> Workspace["Workspace/Library Service"]
    BFF --> Retrieval["Retrieval Service (RAG Query)"]
    BFF --> Review["Spaced Repetition Service"]
    BFF --> Billing["Billing/Entitlement Service"]

    Ingestion --> Queue["SQS/SNS Event Bus"]
    Queue --> Orchestrator["Temporal Workflow Orchestrator"]
    Orchestrator --> Workers["Worker Pool: Fetch, Transcribe/ASR, OCR, Chunk+Embed, Generate, Verify"]

    Workers --> LLMGateway["LLM Gateway"]
    Retrieval --> LLMGateway
    LLMGateway --> Claude["Claude (primary LLM)"]
    LLMGateway --> FallbackLLM["Fallback LLM Provider"]

    Workers --> ASR["ASR Provider (Deepgram/Whisper)"]
    Workers --> Embeddings["Voyage Embeddings"]

    Workers --> Postgres["PostgreSQL + pgvector"]
    Retrieval --> Postgres
    Workspace --> Postgres
    Review --> Postgres
    Billing --> Postgres

    Workers --> ObjectStore["S3 / R2 Object Storage"]

    BFF --> Redis["Redis Cache"]
    Retrieval --> Redis
    Ingestion --> Redis

    Workers --> Otel["OpenTelemetry Collector"]
    BFF --> Otel
    Otel --> Grafana["Grafana / Prometheus"]
    LLMGateway --> Langfuse["Langfuse (LLM Trace Store)"]
```

---

## 2. Components & Responsibilities

| Component | Responsibility |
|---|---|
| **BFF / API Gateway Service** | Single entry point for the web client. Terminates auth, enforces rate limits and plan quotas, validates requests, routes to core services, aggregates responses. |
| **Auth Provider (managed)** | Signup/login, session/token issuance, social auth, (later) enterprise SSO/SAML. |
| **Ingestion Service** | Accepts a YouTube URL or PDF upload, validates it, creates a `SourceItem` record, kicks off the processing workflow. Owns nothing about *how* processing happens. |
| **Workspace/Library Service** | CRUD for workspaces, folders, tags; cross-item search; export generation (Markdown). |
| **Retrieval Service** | Serves chat queries: vector search, prompt assembly, calls the LLM gateway, invokes citation verification, returns a grounded (or declined) answer. |
| **Generation Service** | Produces summaries, key terms, flashcards, and quiz questions from a processed source — invoked by workers during ingestion, not by the user directly. |
| **Spaced Repetition Service** | Owns the review scheduling algorithm (SM-2-class), review queue, mastery scoring. |
| **Billing/Entitlement Service** | Plan tier, usage metering (processing minutes/pages consumed), quota enforcement, upgrade/downgrade logic. |
| **Notification Service** | Tells the user when a source finishes processing or a review is due (in-app, push, email). |
| **Workflow Orchestrator (Temporal)** | Runs the multi-stage ingestion pipeline as a durable, retryable workflow. This is the component directly answering the PRD's "must be resumable, never silently drop" requirement. |
| **Worker Pool** | Stateless, horizontally scalable executors for each pipeline activity: fetch/download, transcription/ASR, OCR, chunking+embedding, content generation, citation verification. |
| **LLM Gateway** | Abstracts the model provider; routes by task (cheap/fast model for flashcards, stronger model for grounded chat); handles provider fallback and cost/token accounting. |
| **Vector + Relational Store (Postgres/pgvector)** | Single system of record for structured data (users, items, cards, schedules) and embeddings, unified to minimize infra for the MVP. |
| **Object Storage** | Raw uploaded PDFs/videos, generated export files. |
| **Cache (Redis)** | Sessions, rate/quota counters, job-status polling, LLM response cache. |
| **Observability Stack** | Tracing, metrics, logs, and LLM-specific prompt/response/grounding tracing. |

---

## 3. Technology Selection & Rationale

| Layer | Chosen | Why | Alternative considered | Why not (for MVP) |
|---|---|---|---|---|
| Frontend | Next.js / React / TypeScript | SSR for marketing/SEO pages, largest hiring pool, one codebase that later extends toward a PWA/mobile-web path | SvelteKit | Smaller ecosystem/hiring pool; not worth it pre-PMF |
| BFF/Gateway | Node.js + TypeScript | Same language as frontend, good for a thin I/O-bound aggregation layer, easy to hire for | Python for everything | Would force AI-heavy services and the thin gateway into one language even though they have very different concerns (see below) |
| Core AI/processing services | Python + FastAPI | Best-in-class AI/ML ecosystem (Whisper, embeddings libraries, LangChain/LlamaIndex-style tooling), matches where the actual product complexity lives | Node/TS end-to-end | Would avoid a two-language stack, but AI tooling in the Node ecosystem is thinner; team would spend effort re-implementing what Python gets for free |
| Workflow orchestration | Temporal (Temporal Cloud, managed) | Durable execution, per-activity retries, and workflow state visibility map directly onto "resumable, never silently drop a job" | AWS Step Functions | Cheaper to start, fully managed, but less flexible for complex branching (the tiered YouTube caption→ASR logic) and locks the workflow definition to AWS |
| | | | Hand-rolled queue + Postgres state machine | Cheapest, but reimplements retry/visibility logic Temporal gives for free — not worth the engineering time this early |
| Queue/event bus | AWS SQS + SNS | Managed, pay-per-use, sufficient throughput for MVP, near-zero ops burden | Apache Kafka (self-hosted or MSK) | Gives replay and stream processing needed later for cross-user analytics, but is operational overhead not justified before Phase 3 |
| Relational + vector store | PostgreSQL + pgvector (managed: RDS/Neon/Supabase) | One database instead of two; JSONB for flexible metadata; pgvector is "good enough" for MVP-scale embedding volumes | Dedicated vector DB (Pinecone/Qdrant/Weaviate) | Better ANN performance at large scale, but adds a second data store and vendor/ops surface before it's needed — see migration trigger in Section 15 |
| Object storage | Amazon S3 | Ecosystem maturity, lifecycle policies, broad tooling support | Cloudflare R2 | Zero egress fees are attractive given large media files, worth revisiting once media re-serving (e.g., in-app video playback) becomes a real cost driver |
| Cache | Redis (Elasticache or Upstash serverless) | Sessions, quota counters, job-status polling, LLM response caching in one place | Memcached | No pub/sub, no data structures needed for quota/rate-limit logic |
| Auth | Clerk (or Auth0) | Pre-built UI, social login, session management, and enterprise SSO available later as a paid tier — matches Phase 3 L&D needs without re-architecture | Build in-house (Postgres + JWT) | Faster to ship now; auth is not a differentiator worth building early |
| LLM | Claude (Anthropic), via an LLM gateway | Strong instruction-following for "cite or decline," long context for source-grounded chat | OpenAI GPT-family as primary | Kept as fallback/second provider in the gateway rather than primary, for redundancy and cost arbitrage on non-critical tasks |
| Embeddings | Voyage AI | Managed, strong retrieval quality, pairs naturally with an Anthropic-centric stack | Self-hosted open embedding model (e.g., BGE) | Cheaper at high volume but adds GPU ops; revisit once embedding volume justifies it |
| ASR (fallback tier only) | Commercial API (Deepgram or hosted Whisper) | No GPU ops burden, pay-per-use matches the fact that ASR is a *fallback*, not the primary path, under the tiered pipeline | Self-hosted Whisper large-v3 on GPU | Cheaper per-minute at high, predictable volume, but not justified until ASR fallback volume is large enough — concrete trigger in Section 15 |
| Observability (metrics/traces) | OpenTelemetry + Grafana/Prometheus | Cost-effective, open standard, avoids per-seat/per-host pricing while the team is small | Datadog | Faster to set up and nicer UX, but materially pricier at scale; revisit if the team lacks bandwidth to run Grafana/Prometheus itself |
| LLM observability | Langfuse | Purpose-built for prompt/response/cost/grounding tracing — turns "hallucination is a trust risk" into a monitored metric | Helicone | Comparable; Langfuse chosen for stronger self-hosting story if data residency becomes a concern |
| CDN/WAF/API edge | Cloudflare | Rate limiting, bot/WAF protection, and CDN in one, cheap at low volume | Full API gateway product (Kong, Apigee) | Overkill until there are multiple external API consumers (Phase 4) or per-tenant policy needs (enterprise) |
| CI/CD | GitHub Actions | Matches wherever the repo lives, no separate CI system to run | CircleCI/Jenkins | No material advantage for this team size |
| IaC | Terraform | Standard, cloud-portable declarative infra | Pulumi | Comparable; Terraform has the larger community/module ecosystem |
| Compute | AWS Fargate (containers, no server management) | Autoscaling containers without managing EC2/Kubernetes | Kubernetes (EKS) | More powerful and portable, but a real ops burden a founding team doesn't need yet; revisit if multi-cloud or very fine-grained scheduling control becomes necessary |

---

## 4. Cloud Architecture

**Primary cloud: AWS.** Broadest maturity across the managed services this design leans on (RDS, SQS/SNS, Fargate, S3, ElastiCache), and the team only needs to learn one provider's operational model.

*Alternative worth naming:* **GCP**, specifically because Gemini's native multimodal video understanding could eventually let some ingestion skip the transcribe→chunk→embed pipeline for certain query types (e.g., "what's shown on screen at 12:34" without a full ASR pass). Not chosen for MVP because Claude is the primary LLM for grounding-quality reasons (Section 6), and mixing "LLM provider for generation" with "cloud provider for infra" doesn't need to be coupled — Claude can be called from AWS-hosted services via API regardless of cloud. This is a Phase 3+ evaluation, not a blocker now.

**Region strategy:** single region for MVP (e.g., `us-east-1`). Multi-region is deferred until there's a concrete driver — most likely EU data residency requirements once the Team/Education tier (Section 4 of the PRD) starts selling into institutions with data-locality requirements.

**Network layout:** public subnet holds only the load balancer/CDN edge; the BFF, core services, workers, database, and cache all sit in private subnets with no direct internet ingress. Workers reach external APIs (ASR, LLM, embeddings) via a NAT gateway, not inbound access.

---

## 5. Storage

**Relational (PostgreSQL, managed):**
- `users`, `workspaces`, `source_items` (status, source type, tier/confidence metadata), `chunks` (with a `pgvector` embedding column + timestamp/page anchor), `flashcards`, `quiz_questions`, `review_schedule` (SM-2 state), `usage_events` (for quota/billing metering).

**Object storage (S3):**
- Raw uploaded PDFs and any user-uploaded video/audio.
- Generated export files (Markdown study guides).
- Lifecycle policy: once a source finishes processing (transcript extracted, chunks embedded), the raw media file can move to an infrequent-access storage class — it's rarely needed again once its derived artifacts exist, and this is a direct, low-effort cost lever given the PRD's cost-efficiency NFR.

**Vector storage (pgvector, embedded in Postgres for MVP):**
- Chosen over a dedicated vector DB specifically to avoid running two data stores during the pre-PMF phase. This is explicitly a "start simple, graduate later" decision — see the migration trigger in Section 15.

**Deletion cascade:** deleting a `source_item` must cascade to its raw object-storage file, its chunks/embeddings, and any flashcards/quiz questions/review state derived from it. This isn't optional cleanup — it's a direct functional requirement from the PRD ("users must be able to fully delete a source and all derived artifacts").

---

## 6. AI Layer

**LLM Gateway.** All LLM calls go through a single internal abstraction rather than services calling a provider SDK directly. This buys two things the PRD explicitly needs: (a) **model tiering by task** — a cheaper/faster model for flashcard and quiz drafting, a stronger model for grounded chat and citation-critical generation, which is a direct cost lever; and (b) **provider fallback** for reliability, without every call site needing to know about it.

**Grounding enforcement (the architectural answer to "hallucination is a trust-ending failure"):**
1. Retrieval always happens before generation — the model only sees retrieved chunks, never open-ended recall.
2. The generation prompt requires every claim to cite a specific chunk (timestamp/page anchor); if no supporting chunk exists, the model must decline rather than answer.
3. A **citation verification stage** — a separate, cheap check (either a second short LLM call or a programmatic check that cited spans exist in the retrieved chunk set) — runs on every generated summary, flashcard, quiz question, and chat answer before it's shown to the user or persisted. Items that fail verification are regenerated or dropped, not silently kept.

This verification stage is the one piece of the AI layer that's non-negotiable regardless of which LLM provider is used — it's what makes "grounded" an enforced property of the system instead of a hope about model behavior.

**ASR tiering (per the PRD's locked decision):** official captions → auto-generated captions → ASR fallback, with source-tier and confidence metadata preserved at every stage and carried through to the retrieval layer (so a low-confidence ASR-derived chunk can, if desired later, be weighted down or flagged in the UI).

**Embeddings and chunking:** chunks are split to preserve their timestamp/page anchor boundaries (never split a chunk across an anchor point), because the anchor is what makes a citation meaningful to the user — a citation that can't be clicked back to a specific moment or page defeats the point.

---

## 7. Authentication & Authorization

- **Authentication** is delegated to a managed provider (Clerk) rather than built in-house: signup/login, session tokens, social auth. This is a speed decision for a founding-stage team, not a permanent architectural stance — Clerk/Auth0 both support enterprise SSO/SAML as a paid add-on, which lines up with the Phase 3 L&D/education tier without requiring a swap later.
- **Authorization** for MVP is simple: every resource (`source_item`, workspace, flashcard set) belongs to exactly one user, and every request is scoped by `user_id` extracted from the verified session token. There is no sharing/collaboration in MVP, so there's no role model to design yet — that arrives in Phase 3 as workspace-level RBAC (owner/collaborator).
- **Service-to-service auth** inside the private network uses short-lived signed tokens between the BFF, core services, and workers — not public-facing, but still authenticated, since a compromised worker shouldn't get a blank check to call any internal service.

---

## 8. Background Workers

Workers are stateless, horizontally scalable containers that execute individual **Temporal activities** — they don't hold pipeline state themselves; Temporal does. Worker types: fetch/download, transcription/ASR, OCR, chunk+embed, content generation, citation verification.

**Scaling:** worker pools scale on queue/task backlog depth. This matters specifically for the ASR fallback path — if ASR is ever moved to self-hosted GPU workers (Section 15), those should scale to zero when idle, since ASR is deliberately the minority path under the tiered pipeline and idle GPU capacity is pure cost with no offsetting value.

**Resumability:** this is where Temporal is doing real work, not just adding process overhead. Each activity (e.g., "transcribe this video") has its own retry policy; if a worker crashes mid-transcription, Temporal resumes from that activity, not from the start of the whole pipeline. This directly satisfies the PRD's non-functional requirement that a failed step must not silently corrupt or drop a workspace item.

---

## 9. Event-Driven Communication

Two distinct mechanisms, deliberately not unified into one:

1. **Workflow-internal orchestration (Temporal):** the ingestion pipeline (fetch → transcribe → chunk → embed → generate → verify) is a deterministic, stateful workflow with well-defined stage order and retry semantics. This is not "pub/sub" — it's a single durable execution.
2. **Cross-service pub/sub (SQS/SNS):** used for looser, fan-out notifications that other services care about but don't need to drive: `source.ready`, `review.due`, `quota.exceeded`. The Notification Service and Billing Service subscribe to these independently of the ingestion workflow's internals.

**Why not Kafka now:** Kafka's real advantage — durable replay and stream processing over an event log — matters most once there's cross-user analytics (e.g., aggregate mastery trends) or Phase 3 collaboration features generating a much higher event volume. Running it well is a genuine operational commitment that isn't justified before then. SQS/SNS covers the MVP's actual needs at a fraction of the ops cost.

---

## 10. Caching

Redis serves several distinct purposes, worth naming separately because they have different invalidation rules:

- **Session/auth cache** — short TTL, invalidated on logout/token refresh.
- **Rate-limit and quota counters** — per-user, per-plan-tier counters (processing minutes/pages consumed this period) checked on every ingestion request.
- **Job-status cache** — lets the client poll (or receive a websocket push backed by) processing status without hitting Postgres on every poll.
- **LLM response cache** — keyed on a hash of (question, source_id, model version); this is a direct cost-efficiency lever, since repeated or near-duplicate chat questions against the same source are common (many students asking a lecture the same clarifying question) and shouldn't each trigger a fresh LLM call.

**Invalidation:** any edit or deletion of a source invalidates its associated cached answers; the LLM response cache also carries a TTL independent of edits, so answers get refreshed if the underlying model or prompt changes.

---

## 11. API Gateway

For MVP, "API gateway" is **Cloudflare (edge CDN + WAF + rate limiting) in front of a thin BFF service**, not a dedicated API gateway product. The BFF handles authentication, request validation, routing to core services, and response shaping for the web client.

A full API gateway product (Kong, Apigee, AWS API Gateway with usage-plan features) is deliberately deferred — it earns its keep once there are multiple external API consumers to manage (Phase 4's public developer API) or per-tenant policy requirements (enterprise customers with custom rate limits/IP allowlists). Introducing that complexity before either exists would be solving a problem the product doesn't have yet.

---

## 12. Observability

- **Tracing/metrics/logs:** OpenTelemetry instrumentation across all services, exported to a Grafana/Prometheus stack. Chosen over Datadog for MVP cost discipline — Datadog's per-host/per-seat pricing adds up quickly and isn't justified before there's revenue to support it; worth revisiting if the team doesn't have bandwidth to keep Grafana/Prometheus healthy itself.
- **LLM-specific observability (Langfuse):** every prompt, response, token cost, and citation-verification outcome is traced. This is what turns the PRD's "hallucination is a trust-ending failure" from a stated concern into an actual monitored signal — specifically, a **grounding-verification failure rate** metric, tracked per model and per task type, with alerting if it drifts upward.
- **Key alerts:** pipeline stage failure rate, grounding-verification failure rate, per-item processing cost drift (against the PRD's cost-efficiency NFR), queue/workflow backlog depth, and p95/p99 processing latency against the PRD's 3–5 minute target for a 20-minute video or 20-page PDF.

---

## 13. Deployment Architecture

- **Environments:** dev, staging, prod, plus ephemeral preview environments per pull request for the frontend.
- **CI/CD:** GitHub Actions runs lint/test on every PR, builds containers, and deploys to Fargate (services/workers) or Vercel (frontend) on merge to main; Terraform changes go through plan/apply gated by review, never applied ad hoc.
- **Release strategy:** rolling deploys for stateless services (BFF, core services); workers finish or checkpoint their current activity before shutting down during a deploy (Temporal makes this safe by design — an in-flight activity resumes on a new worker rather than being lost). Risky changes (e.g., adjustments to the citation-verification logic) ship behind a feature flag so they can be disabled without a redeploy if grounding-failure-rate alerts fire.
- **Infra as code:** Terraform manages VPC, subnets, managed database/cache/queue provisioning, and Fargate service definitions, so environment parity (dev/staging/prod) is enforced by code rather than manual console changes.

---

## 14. Mermaid Diagrams

### 14.1 Overall Architecture

```mermaid
flowchart TB
    User["User Browser"] --> CDN["Cloudflare CDN / WAF"]
    CDN --> BFF["BFF / API Gateway Service (Node.js/TS)"]

    BFF --> AuthProvider["Managed Auth Provider (Clerk)"]
    BFF --> Ingestion["Ingestion Service"]
    BFF --> Workspace["Workspace/Library Service"]
    BFF --> Retrieval["Retrieval Service (RAG Query)"]
    BFF --> Review["Spaced Repetition Service"]
    BFF --> Billing["Billing/Entitlement Service"]

    Ingestion --> Queue["SQS/SNS Event Bus"]
    Queue --> Orchestrator["Temporal Workflow Orchestrator"]
    Orchestrator --> Workers["Worker Pool: Fetch, Transcribe/ASR, OCR, Chunk+Embed, Generate, Verify"]

    Workers --> LLMGateway["LLM Gateway"]
    Retrieval --> LLMGateway
    LLMGateway --> Claude["Claude (primary LLM)"]
    LLMGateway --> FallbackLLM["Fallback LLM Provider"]

    Workers --> ASR["ASR Provider (Deepgram/Whisper)"]
    Workers --> Embeddings["Voyage Embeddings"]

    Workers --> Postgres["PostgreSQL + pgvector"]
    Retrieval --> Postgres
    Workspace --> Postgres
    Review --> Postgres
    Billing --> Postgres

    Workers --> ObjectStore["S3 / R2 Object Storage"]

    BFF --> Redis["Redis Cache"]
    Retrieval --> Redis
    Ingestion --> Redis

    Workers --> Otel["OpenTelemetry Collector"]
    BFF --> Otel
    Otel --> Grafana["Grafana / Prometheus"]
    LLMGateway --> Langfuse["Langfuse (LLM Trace Store)"]
```

### 14.2 Request Flow — Grounded Chat Query

```mermaid
sequenceDiagram
    actor User
    participant Web as Web App
    participant CDN as CDN / WAF
    participant BFF as BFF / API Gateway
    participant Auth as Auth Provider
    participant Cache as Redis
    participant Retr as Retrieval Service
    participant DB as Postgres + pgvector
    participant LLM as LLM Gateway
    participant Verify as Citation Verifier

    User->>Web: Ask a question in chat
    Web->>CDN: HTTPS request
    CDN->>BFF: Forward (WAF / rate limit passed)
    BFF->>Auth: Validate session token
    Auth-->>BFF: Valid (user_id, plan_tier)
    BFF->>Cache: Check quota / rate limit
    Cache-->>BFF: OK
    BFF->>Retr: query(question, source_id)
    Retr->>Cache: Check cached answer (question hash, source_id)
    alt Cache hit
        Cache-->>Retr: Cached grounded answer
    else Cache miss
        Retr->>DB: Vector similarity search (top-k chunks)
        DB-->>Retr: Ranked chunks + timestamp/page metadata
        Retr->>LLM: Generate answer (context = chunks; cite or decline)
        LLM-->>Retr: Draft answer + citations
        Retr->>Verify: Validate citations resolve to retrieved chunks
        alt Grounded
            Verify-->>Retr: Pass
        else Not grounded
            Verify-->>Retr: Fail -> respond "not found in source"
        end
        Retr->>Cache: Store answer (TTL)
    end
    Retr-->>BFF: Answer + citations
    BFF-->>Web: Response
    Web-->>User: Render answer with clickable citations
```

### 14.3 AI Processing Pipeline — Source Ingestion

```mermaid
flowchart TD
    Start(["User submits YouTube URL or PDF"]) --> Create["Ingestion Service creates SourceItem (status = pending)"]
    Create --> Enqueue["Enqueue ProcessSource workflow (Temporal)"]
    Enqueue --> TypeCheck{"Source type?"}

    TypeCheck -->|YouTube| YTFetch["Fetch video metadata"]
    YTFetch --> CapCheck{"Official captions available?"}
    CapCheck -->|Yes| UseOfficial["Use official captions (high confidence)"]
    CapCheck -->|No| AutoCheck{"Auto-generated captions available?"}
    AutoCheck -->|Yes| UseAuto["Use auto captions (medium confidence, tagged)"]
    AutoCheck -->|No| ASRFallback["Extract audio, run ASR (timestamps + confidence)"]

    TypeCheck -->|PDF| PDFExtract["Extract text layer"]
    PDFExtract --> TextDensity{"Sufficient text density?"}
    TextDensity -->|Yes| UseText["Use extracted text"]
    TextDensity -->|No| OCR["Run OCR (scanned document)"]

    UseOfficial --> Normalize
    UseAuto --> Normalize
    ASRFallback --> Normalize
    UseText --> Normalize
    OCR --> Normalize

    Normalize["Normalize transcript/text; attach source-tier and confidence metadata"] --> Chunk["Semantic chunking (preserve timestamp/page anchors)"]
    Chunk --> Embed["Generate embeddings (Voyage)"]
    Embed --> Store["Upsert vectors + metadata into pgvector"]

    Store --> ParallelGen{"Generate artifacts in parallel"}
    ParallelGen --> Summary["Multi-depth summaries"]
    ParallelGen --> Terms["Key terms / glossary"]
    ParallelGen --> Cards["Flashcards (grounded)"]
    ParallelGen --> Quiz["Quiz questions (grounded)"]

    Summary --> Verify["Citation / grounding verification pass"]
    Terms --> Verify
    Cards --> Verify
    Quiz --> Verify

    Verify --> GroundCheck{"All claims traceable to source chunks?"}
    GroundCheck -->|No| Regen["Regenerate or drop ungrounded item"]
    Regen --> Verify
    GroundCheck -->|Yes| Ready["Mark SourceItem status = ready"]

    Ready --> Notify["Emit event: notify user (in-app / push)"]
    Notify --> End(["Workspace unlocked: chat, flashcards, quiz, review"])
```

---

## 15. Trade-offs, Alternatives & Migration Triggers

| Decision | Chosen for MVP | Alternative | Concrete trigger to revisit |
|---|---|---|---|
| Service topology | Small set of modular services, one team | Full microservices mesh | Team grows past the size where one team can reason about the whole system, or distinct components need independently scaling/deploying teams |
| Vector store | pgvector inside Postgres | Dedicated vector DB (Qdrant/Pinecone) | Embedding count exceeds roughly 5–10M rows, or p95 retrieval latency degrades past target under real load |
| Queue/event bus | SQS/SNS | Kafka (self-hosted or MSK) | Cross-user analytics or Phase 3 collaboration features need event replay/stream processing, not just fan-out notification |
| ASR | Commercial API (Deepgram/hosted Whisper), fallback-only | Self-hosted Whisper on GPU | ASR fallback volume becomes large and predictable enough that self-hosted per-minute cost beats API pricing net of GPU ops overhead |
| Embeddings | Voyage AI (managed) | Self-hosted open embedding model | Embedding volume is high enough that self-hosting cost savings outweigh added GPU ops burden |
| Workflow orchestration | Temporal Cloud (managed) | Self-hosted Temporal cluster | Data residency or cost at scale makes self-hosting clearly cheaper than the managed offering |
| API gateway | Cloudflare + thin BFF | Full API gateway product (Kong/Apigee) | Phase 4 public developer API ships, or enterprise customers require per-tenant rate-limit/IP-allowlist policies |
| Observability metrics | Grafana/Prometheus (self-run) | Datadog (managed) | Team lacks bandwidth to keep the self-run stack healthy, or engineering time saved outweighs the per-host cost |
| Compute | AWS Fargate | Kubernetes (EKS) | Multi-cloud requirement emerges, or scheduling needs outgrow what Fargate offers |
| Region | Single region (us-east-1) | Multi-region | Team/Education tier sells into institutions with EU (or other) data-residency requirements |

---

## 16. Open Architectural Risks

- **Citation verification cost/latency.** Running a verification pass on every generated artifact adds LLM calls and latency to the pipeline. This is treated as non-negotiable per the PRD, but the *verification method* (a second LLM call vs. a cheaper programmatic span-matching check) needs a prototype-stage cost/accuracy comparison before committing to one approach at scale.
- **pgvector at scale is genuinely unproven for this product's eventual query patterns** (cross-resource search in Phase 2, concept-linking in Phase 3) — the migration trigger in Section 15 should be checked against real usage data early, not assumed away.
- **Temporal Cloud vendor dependency.** Durable workflow execution is core to the "never silently drop a job" guarantee — an outage or pricing change from Temporal Cloud is a real dependency risk worth monitoring, with self-hosting as the documented fallback (Section 15).
- **LLM provider concentration on Claude.** The LLM gateway is designed for fallback, but that path should be tested under real failure conditions before launch, not left as a theoretical capability.
