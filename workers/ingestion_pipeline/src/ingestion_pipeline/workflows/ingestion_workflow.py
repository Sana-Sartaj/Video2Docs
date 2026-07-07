"""Ingestion Workflow Orchestrator.

Encodes the full pipeline (fetch -> tier decision -> transcribe/OCR if
needed -> chunk/embed -> generate -> verify -> ready) as a single durable
Temporal workflow, with per-activity retry policies — the direct
implementation of PRD.md's "must be resumable, never silently drop a job"
requirement. See IMPLEMENTATION_ROADMAP.md, Tier 3, item 12, and
ARCHITECTURE.md Section 14.3 for the full stage diagram.
"""
