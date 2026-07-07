"""Ingestion Intake module.

Owns the `source_items` table's lifecycle (DATABASE.md Section 2.7). Accepts
a YouTube URL or PDF upload, checks quota via the billing module, and
enqueues the ingestion workflow run by workers/ingestion_pipeline.
See IMPLEMENTATION_ROADMAP.md, Tier 3, item 8.
"""
