# AI Learning Companion — Product Requirements Document

**Status:** Draft v0.1 — pre-design, pre-implementation
**Owner:** Founding CTO/PM
**Last updated:** 2026-07-07

---

## 1. Vision

A world where consuming educational content and *actually learning* it are the same act — where any video, paper, book, or podcast a person engages with becomes something they understand deeply and remember, not something they passively scrolled past.

## 2. Mission

Turn any piece of educational content into an interactive workspace that helps people understand it faster, retain it longer, and connect it to what they already know — replacing the current workflow of five disconnected tools (player/reader, notes app, flashcard app, search, and a chatbot) with one.

**Core value proposition (decided):** AI Learning Companion transforms any educational content — videos, documents, podcasts, articles, and research papers — into an interactive, personalized learning workspace. Instead of passively consuming hours of content, users get structured summaries, visual explanations, step-by-step guides, quizzes, flashcards, and an AI tutor that can answer questions. The value is helping people learn faster, understand more deeply, and retain knowledge with significantly less time and effort.

*Sequencing note:* this is the full-vision value prop. The MVP (Section 8) still sequences delivery — retention mechanics (flashcards/quizzes/spaced repetition) and grounded tutor chat ship first as the differentiated core; visual explanations/diagrams and step-by-step guides layer in during Phase 2 once the core loop is validated (see Section 16, item 3).

## 3. Problem Statement

Learners today consume enormous volumes of educational content — YouTube lectures, PDFs, papers, podcasts, books — but consumption is passive:

- **No retention loop.** Watching a 40-minute lecture or reading a paper produces a fleeting impression, not durable knowledge. There's no built-in mechanism to test recall or revisit weak spots.
- **Manual, fragmented note-taking.** Learners copy-paste timestamps, screenshot slides, or type notes by hand into a separate app, losing the link back to the source.
- **No way to interrogate content.** Learners can't easily ask "wait, what did they mean by X at 12:34?" without scrubbing back and forth.
- **Tool fragmentation.** A serious learner today stitches together a video player, Notion/Obsidian, Anki, and ChatGPT — the friction of moving between them is high enough that most people simply don't do it, and revert to passive consumption.
- **Point solutions, not a workspace.** Existing tools (transcript generators, summarizers, flashcard makers) solve one step. None chain ingestion → understanding → assessment → retention into a single flow.

## 4. Target Audience

Ranked by strategic priority — **primary MVP target decided: students** (see Section 16, item 5, for the monetization trade-off this implies and how it's being mitigated):

1. **Students (university & self-directed)** — primary MVP design target. Highest volume, highest word-of-mouth potential, lowest willingness-to-pay directly; monetization plan leans on freemium conversion and eventual institutional/parent-adjacent channels rather than assuming high direct-to-student conversion (see Section 14).
2. **Career-switchers / upskilling professionals** — learning via YouTube courses, docs, and papers outside formal education; moderate-to-high willingness-to-pay. Secondary MVP audience and primary near-term revenue driver.
3. **Graduate students & researchers** — heavy paper/PDF consumption; needs synthesis and citation tracking.
4. **Corporate L&D / enterprise teams** — converting internal training video/audio into searchable, trackable modules; highest willingness-to-pay, longest sales cycle.
5. **Educators/creators** — want to turn their own lecture content into an interactive course experience for their audience.

## 5. User Personas

**Aisha — Undergraduate Student (Persona: Primary MVP Target)**
Juggling four courses, each with hours of recorded lectures and assigned PDFs/readings. Cramming and passive rewatching aren't working — she needs to know what she actually doesn't understand before the exam, not after. Wants quizzes and flashcards generated automatically from lecture recordings and readings, a study streak/habit to keep her on pace across the semester, and a free tier good enough to rely on without a credit card.

**Priya — Grad Student (Persona: Researcher)**
Reads 8–10 papers a week for her thesis. Needs fast synthesis, the ability to ask a paper direct questions ("what dataset did they use, and how does it compare to Chen et al.?"), and to track how concepts recur across papers she's already read.

**Marcus — Career Switcher (Persona: Self-Directed Learner)**
Watching a 40-hour YouTube data science course nights and weekends. Wants structured notes he doesn't have to write himself, quizzes to check he actually understood a lecture before moving to the next, and a way to see his progress across the whole course.

**Elena — Corporate L&D Manager (Persona: Enterprise Buyer)**
Has 200 hours of recorded internal training and onboarding video that nobody rewatches. Wants to turn it into searchable, quiz-backed modules she can assign and track completion/mastery for, without re-authoring everything by hand.

**Dev — Podcast Commuter (Persona: Casual Learner)**
Listens to long-form interview podcasts on the commute. Wants to capture the 2–3 ideas that mattered without stopping to type, and revisit them later as flashcards.

## 6. User Stories

**Ingestion**
- As a learner, I want to paste a YouTube URL and get a processed workspace in minutes, so I don't have to watch passively.
- As a learner, I want to upload a PDF (textbook chapter, paper, lecture slides) and have it indexed the same way as a video.
- As a learner, I want to know *before* I commit that a source was processed accurately (e.g., transcript quality, OCR confidence), so I trust what follows.

**Understanding**
- As a learner, I want a summary at multiple depths (one-paragraph, one-page, full outline) so I can choose how much time to invest.
- As a learner, I want to ask the content a question and get an answer grounded in and cited to the specific source (with timestamp or page number), so I can verify it myself.
- As a learner, I want key terms defined in context, so I don't have to leave the workspace to look something up.

**Retention**
- As a learner, I want flashcards and quiz questions generated automatically from what I just consumed, so I don't have to author them myself.
- As a learner, I want to be prompted to *attempt* an answer before I see it, so I'm not just passively rereading the AI's summary and fooling myself into thinking I've learned it.
- As a learner, I want spaced repetition review across everything I've studied, so material resurfaces before I forget it.

**Organization & Recall**
- As a learner, I want to search across everything I've ever processed, so I can find "that video where they explained backpropagation" without remembering which one it was.
- As a learner, I want to see when a concept from a new source connects to something I studied before, so my knowledge compounds instead of staying siloed per-video.

**Enterprise/Teacher-specific**
- As an L&D manager, I want to assign a processed module to my team and see completion and quiz performance, so I know training actually landed.
- As an educator, I want to publish an interactive version of my lecture series others can self-study from.

## 7. Feature List (Full Surface — not all MVP)

**Ingestion & Processing**
- YouTube URL import (captions/official transcript first; ASR fallback)
- PDF upload (text + OCR for scanned docs)
- Article/URL import (web scraping + readability extraction)
- Uploaded video/audio (user's own recordings — lectures, meetings)
- Podcast RSS/audio import
- EPUB/book import
- Research paper import (arXiv, DOI resolution, citation graph parsing)
- Lecture notes (typed or scanned/handwritten via OCR)

**Understanding Layer**
- Multi-depth AI summaries (TL;DR / detailed / full outline)
- Auto chapter/topic segmentation
- Grounded chat with the source (RAG, mandatory citations to timestamp/page)
- Key terms & glossary extraction
- Concept maps / mind maps
- "Explain like I'm 5" / difficulty-adjustable explanations
- Multi-language support & translation

**Retention Layer**
- Auto-generated flashcards (with active-recall gating, not just show/reveal)
- Auto-generated quizzes (multiple choice, short answer, graded)
- Spaced repetition scheduling (SM-2 or similar)
- Confidence-based self-rating on recall
- Mastery tracking per concept/topic

**Organization**
- Personal library/workspace
- Tagging, folders, collections
- Cross-resource search
- Cross-resource concept linking ("this also appears in...")

**Output & Sharing**
- Export to Markdown/PDF study guides
- Export flashcards to Anki
- Export notes to Notion/Obsidian
- Shareable read-only workspace links

**Collaboration**
- Shared workspaces / study groups
- Comments/annotations visible to collaborators
- Teacher-assigned content with completion tracking

**Progress & Analytics**
- Personal dashboard (streaks, mastery scores, time studied)
- Admin dashboard for teams (completion, quiz performance)

**Platform**
- Browser extension (capture while watching YouTube natively)
- Mobile app (podcast capture, on-the-go review)
- LMS integrations (Canvas, Google Classroom) for education tier
- Public API for developers

## 8. MVP Features

Deliberately narrow, designed first for the student persona (Aisha). The MVP proves one thing: *the ingest → understand → retain loop is good enough that people come back* — specifically, that it survives being used across a real semester, not just a single cram session. It does not try to prove breadth of ingestion or collaboration.

**In scope:**
- Ingestion: **YouTube URL + PDF upload only** (covers video and document — the two dominant modalities, forces the core pipeline to be source-type-agnostic in architecture from day one)
- Transcription/extraction with a visible confidence/quality indicator
- Multi-depth summary (short + detailed)
- Grounded chat with mandatory citations (timestamp for video, page for PDF)
- Auto-generated flashcards **with active-recall gating** (must attempt before reveal)
- Auto-generated quiz (multiple choice + short answer)
- Basic spaced repetition review queue
- Personal library (single user, no collaboration)
- Markdown export
- Web app only, single-user accounts

**Explicitly out of scope for MVP:** podcasts, articles, books, uploaded video/audio, browser extension, mobile app, collaboration, LMS integration, concept maps, API.

## 9. Future Features (Post-MVP, Phased)

**Phase 2 — Expand ingestion & habit loop**
- Articles/URLs, podcasts, uploaded video/audio
- Browser extension for one-click capture
- Concept maps, cross-resource linking
- Mobile app for on-the-go review

**Phase 3 — Collaboration & Enterprise**
- Shared workspaces, study groups
- Teacher/L&D assignment + tracking dashboards
- LMS integrations
- Books/EPUB, research paper citation graphs

**Phase 4 — Platform**
- Public API
- Adaptive learning paths (sequencing what to study next based on mastery gaps)
- Marketplace for educator-published interactive courses

## 10. Functional Requirements

- **YouTube transcript acquisition must use a tiered fallback pipeline (decided):**
  1. **Official creator-uploaded captions** — primary source when available; highest accuracy, includes punctuation/speaker segmentation.
  2. **YouTube auto-generated captions** — used when official captions are absent; tagged in metadata as medium-confidence.
  3. **ASR fallback** (e.g., Whisper large-v3 or a commercial ASR service) — used when no captions exist or caption quality is poor; must preserve timestamps and per-segment confidence scores.
  Every transcript, regardless of tier, must carry a source-tier and confidence field visible downstream (surfaced to the user per the extraction-quality requirement below, and used to gate whether that segment can support a cited chat answer or flashcard).
- System must transcribe/extract source content and report an extraction-quality signal to the user (not silently fail on poor audio/scan quality).
- System must chunk and embed content for retrieval, preserving source-position metadata (timestamp or page number) on every chunk.
- Chat responses must be grounded in retrieved chunks and must cite the specific source location; the system must decline or flag when a question cannot be answered from the source rather than fabricating an answer.
- Flashcard/quiz generation must derive questions only from processed content, tagged with the source location they came from.
- Spaced repetition scheduler must track per-card recall history and adjust intervals accordingly (SM-2-class algorithm).
- Users must be able to create, rename, organize, delete, and export workspace items.
- Search must operate across all of a user's processed content, not per-item only.
- Export must support at minimum Markdown; MVP+1 adds Anki and Notion formats.
- All processing must be resumable/retryable — a failed transcription or generation step must not silently corrupt or drop the workspace item.

## 11. Non-Functional Requirements

- **Latency:** A typical 20-minute video or 20-page PDF should be fully processed (transcript/extraction + summary) in under 3–5 minutes; longer sources should stream partial results rather than block on full completion.
- **Accuracy & trust:** Grounding is non-negotiable — hallucinated answers in an educational product destroy trust faster than in most other categories. Every AI-generated claim in chat, flashcards, or quizzes must be traceable to source.
- **Privacy & security:** Uploaded PDFs and videos may be proprietary (internal lecture recordings, unpublished papers). Content must be encrypted at rest and in transit, access-scoped per user/workspace, and never used to train models without explicit opt-in.
- **Data retention/deletion:** Users must be able to fully delete a source and all derived artifacts (transcript, embeddings, flashcards) on request.
- **Cost efficiency:** Processing cost per item (ASR + LLM calls) must be tracked and stay materially below the revenue/margin the pricing tier supports — this is a first-order constraint on what "unlimited" can mean in any free tier.
- **Scalability:** Architecture must treat "source type" as a pluggable input adapter feeding a common pipeline (extract → chunk → embed → generate), so adding article/podcast/book support later doesn't require rebuilding the core.
- **Accessibility:** WCAG 2.1 AA compliance for the web app; captions/transcripts already being core to the product should be leveraged for accessibility, not treated as a separate concern.
- **Reliability:** Processing pipeline failures must be visible to the user with retry, not silent.

## 12. Success Metrics

**Activation**
- % of new signups who process at least one source within their first session
- Time-to-first-value (signup → first summary/chat interaction)

**Engagement**
- Weekly active learners (return within 7 days of first item)
- Average review sessions per week per active user
- Flashcard/quiz completion rate (not just generation — completion is the real signal)

**Learning outcomes** (the metric that actually differentiates this product)
- Quiz score improvement across repeated review of the same material
- Recall retention rate over time (spaced repetition performance curve)

**Business**
- D7 / D30 / D90 retention
- Free-to-paid conversion rate
- Cost per processed item vs. revenue per tier (margin health)
- NPS, specifically asked in terms of "did this help you remember," not just satisfaction

## 13. Risks

- **Hallucination risk in an education product is worse than in most categories** — a wrong "fact" from a chatbot is embarrassing; a wrong fact baked into a flashcard a student memorizes and repeats on an exam is a trust-ending failure. Grounding/citation must be enforced at the architecture level, not bolted on.
- **Copyright/ToS exposure** — transcribing and redistributing derived content from YouTube videos, paywalled articles, or copyrighted books carries legal risk that varies by jurisdiction and content type. YouTube's official caption/API access is safer than scraping; books and paywalled articles need a clear legal review before ingestion is enabled.
- **Compute cost risk** — long-form video (multi-hour lectures) and long documents (300-page books) are expensive to transcribe/OCR and to run repeated LLM generation over (summary + chat + flashcards + quizzes). A generous free tier sized by "number of items" rather than "processing volume" can become financially unsustainable quickly.
- **Direct competition from well-funded incumbents** — Google's NotebookLM already does grounded summarization and chat over uploaded sources for free, and is improving fast. Competing on ingestion + chat alone is not defensible; the retention/assessment loop (flashcards, quizzes, spaced repetition, mastery tracking) is the wedge NotebookLM does not prioritize.
- **Scope creep across too many personas** — students, professionals, researchers, and enterprise L&D have different core needs (habit/retention vs. synthesis/citation vs. compliance tracking). Building for all four simultaneously in the MVP risks building something mediocre for everyone.
- **Retention/churn risk inherent to study tools** — study and flashcard apps historically see steep usage drop-off once the triggering event (an exam, a course) ends. The product needs a habit loop that survives past a single course/deadline, or it will follow Anki/Quizlet's seasonal usage pattern.
- **"Illusion of competence" risk** — if the AI does all the summarizing and question-writing and the learner just reads/reveals answers, they can feel like they've learned without the effortful retrieval that actually produces retention. This must be designed against explicitly (see Section 15 below), not left as a side effect.

## 14. Monetization

- **Free tier:** Limited processing volume (e.g., a fixed number of minutes of video / pages of PDF per month), core features (summary, chat, flashcards) but capped review/quiz depth. This is the primary experience for the MVP's primary persona (students) — it needs to be genuinely good enough to build a semester-long habit, not a crippled trial, since the student-first decision means most day-one users will never see a paywall.
- **Pro subscription (individual):** Unlimited/high-volume processing, full spaced repetition, advanced quiz types, export to Anki/Notion, priority processing speed. Primary near-term revenue target: professionals and career-switchers with real willingness to pay, plus the subset of students willing to pay for unlimited processing during exam season.
- **Team/Education tier:** Per-seat pricing, shared workspaces, assignment + completion tracking, admin dashboard, LMS integration. Primary target: corporate L&D and institutions — the highest-margin, longest-sales-cycle segment.
- **Usage-based add-ons:** Credit packs for exceptionally long sources (multi-hour lectures, full books) beyond subscription caps.
- **Longer-term:** Developer API (usage-based), educator marketplace (rev-share on published interactive courses).

Recommendation: treat the free tier as a growth engine funded by Pro/Team revenue, not as a segment expected to monetize directly — mirrors the economics of Duolingo/Notion rather than assuming ad revenue or high student conversion.

## 15. Roadmap

**Phase 0 — Validate (4–6 weeks)**
Talk to 20–30 students (Aisha persona) with a low-fidelity prototype (even manual/Wizard-of-Oz: process one lecture by hand and show them the resulting workspace). Confirm the retention loop, not just the summarization, is what makes them come back — and specifically test whether the habit survives past a single exam, since that's the churn pattern most likely to sink a student-first product.

**Phase 1 — MVP (approx. 3 months)**
YouTube + PDF ingestion, grounded chat, flashcards with active-recall gating, quizzes, spaced repetition, personal library, Markdown export. Ship to a closed beta of the validated personas.

**Phase 2 — Expand habit surface (approx. 2–3 months post-MVP)**
Articles, podcasts, uploaded audio/video, browser extension, mobile review app, concept maps. Goal: increase ingestion breadth and daily-review touchpoints.

**Phase 3 — Collaboration & Enterprise (approx. 3–4 months)**
Shared workspaces, teacher/L&D assignment and tracking, LMS integrations, books/papers with citation graphs. Goal: open the higher-ARPU segment.

**Phase 4 — Platform (ongoing)**
Public API, adaptive learning paths, educator marketplace.

---

## 16. Assumptions Challenged & Recommendations

1. **"Any educational resource" is not a viable v1 scope.** Eight ingestion types on day one means mediocre support everywhere and a bloated pipeline before you've validated the core loop. Recommendation: MVP ingestion is YouTube + PDF only — video and document cover the large majority of real usage and force the architecture to be source-agnostic without the cost of building eight adapters up front.

2. **The real competitive threat is Google NotebookLM, and "summarize + chat over sources" alone does not beat it.** NotebookLM already does grounded, cited chat over uploaded sources for free, backed by Gemini, with a massive distribution advantage. If this product's wedge is ingestion + chat, it loses. The wedge has to be the **retention and assessment loop** — flashcards, quizzes, spaced repetition, mastery tracking over time — which is a workflow NotebookLM does not own and is harder to bolt on than to build in from the start. Recommend treating Section 7's "Retention Layer" as the actual core product, not a feature alongside summarization.

3. **"Interactive learning workspace" is currently vague enough to mean three different products** — (a) faster consumption/summarization, (b) durable retention via testing, or (c) organizing/connecting knowledge across sources long-term (a personal knowledge graph). These pull toward different UX and different metrics. **Decision:** the stated core value proposition (Section 2) deliberately keeps the full scope — summaries, visual explanations, step-by-step guides, quizzes/flashcards, and an AI tutor — as the long-run vision, rather than narrowing to retention alone. That's a reasonable vision-level answer, but it does not resolve the sequencing question: the MVP (Section 8) still ships retention mechanics and grounded chat first and defers visual explanations/diagrams and step-by-step guides to Phase 2, because those are the pieces with the least NotebookLM overlap and the clearest "did this actually help me learn" signal to validate against. Watch for scope pressure to pull diagrams/visual generation into the MVP before the core loop is proven — that's the concrete risk this decision creates.

4. **Passive AI-generated flashcards can recreate the very passivity the product is meant to fix.** Learning science is clear that effortful retrieval (attempting to answer before seeing the answer) drives retention far more than re-reading AI-generated summaries — the "illusion of competence" problem. If flashcards/quizzes are just "AI writes both question and answer, user clicks reveal," the product risks being a better-produced version of the same passive consumption it claims to solve. Recommendation: bake active-recall gating (attempt-before-reveal, confidence self-rating) into the MVP as a non-negotiable functional requirement, not a later polish item.

5. **Target audience breadth vs. monetization reality — decided: students first, eyes open.** Students are the highest-volume, most vocal, most word-of-mouth-driven audience — and historically among the worst-monetizing (see Quizlet, Chegg's reliance on ads/low ARPU, Anki staying free/donation-supported). The decision has been made to design the MVP for students anyway, which is defensible for distribution and habit formation, but it means the business plan cannot assume students fund the company. Mitigation now built into this PRD: (a) career-switching professionals are kept as the secondary MVP audience and primary near-term revenue driver (Section 4), (b) the free tier is being built to be genuinely good rather than a crippled trial, on the assumption that most revenue in year one comes from the Pro/Team tiers and from students who convert during high-stakes periods (exams), not from broad student-base monetization. This should be revisited explicitly at the Phase 0 validation checkpoint — if professional conversion doesn't materialize either, the monetization plan needs a harder look (e.g., institutional/campus licensing sold to universities rather than individual students).

6. **Copyright exposure on YouTube ingestion needs a legal answer before, not after, building it.** Extracting and processing YouTube video content — even via official captions — for a commercial product touches YouTube's Terms of Service and underlying content copyright in ways that vary by how derived content (summaries, quiz questions) is stored, displayed, and shared. This should be a resolved legal question before Phase 1 ships publicly, not discovered afterward. Same applies, more acutely, to books/EPUBs and paywalled articles in later phases.

7. **Cost model needs to be usage-metered, not item-metered, from the start.** "5 free items per month" breaks down instantly if one item is a 3-hour lecture and another is a 2-page article — the compute cost difference is enormous. Recommend metering the free tier by processing volume (minutes of audio/video, pages of document) rather than item count, to avoid a free tier that's quietly unprofitable at scale.

---

## 17. Decisions Locked (2026-07-07)

- **Primary MVP persona: students** (Aisha), with career-switching professionals as the secondary MVP audience and primary near-term revenue driver. Monetization risk this creates is tracked in Section 16, item 5.
- **Core value proposition:** the full vision (summaries, visual explanations, step-by-step guides, quizzes/flashcards, AI tutor) is the stated long-run positioning; MVP sequencing still prioritizes retention mechanics + grounded chat first (Section 16, item 3).
- **YouTube ingestion: tiered hybrid pipeline** — official captions → auto-generated captions → ASR fallback, with source-tier and confidence metadata preserved at every stage (Section 10).

## Open Decisions Still Needing Your Call

- **Legal review of YouTube ingestion** (Section 16, item 6) is still unresolved and should happen before Phase 1 ships publicly — the ASR fallback in particular increases derived-content exposure beyond what official-captions-only would carry.
- **Free-tier metering unit** — confirm processing-volume-based limits (minutes/pages) rather than item-count limits, given the tiered YouTube pipeline now makes per-item cost even more variable (a captionless multi-hour lecture routed through ASR costs far more than a captioned short video).
- **Phase 0 validation checkpoint criteria** — define in advance what "professional conversion didn't materialize" looks like numerically, so the institutional/campus-licensing fallback (Section 16, item 5) has a clear trigger rather than being decided ad hoc later.
