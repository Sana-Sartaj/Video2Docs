"""Ingestion pipeline worker.

Runs the durable, resumable Temporal workflow that turns a submitted YouTube
URL or PDF into chunks, embeddings, and generated content — see
IMPLEMENTATION_ROADMAP.md, Tier 3 (items 8-12) and Tier 4 (items 13-14).
"""
