"""Retrieval / RAG Chat module.

Owns the `chat_sessions` and `chat_messages` tables (DATABASE.md Sections
2.18, 2.19). Every answer must pass the shared citation_verification
contract before being persisted or returned — this is the product's
highest-priority-for-correctness module (see ARCHITECTURE.md Section 6 and
IMPLEMENTATION_ROADMAP.md, Tier 5, item 15).
"""
