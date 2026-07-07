"""Content Generation module (read surface).

Serves generated summaries, key terms, flashcards, and quiz questions
(DATABASE.md Sections 2.10-2.13). The generation *execution* itself runs as a
Temporal activity in workers/ingestion_pipeline — this module only exposes
the read API once content exists. See IMPLEMENTATION_ROADMAP.md, Tier 4,
item 14.
"""
