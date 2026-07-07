"""Grounding/citation verification contract.

This is shared (not owned by core_api or the worker alone) because both the
async Content Generation pipeline and the synchronous Retrieval/RAG Chat
service must enforce the same "cite or decline" rule from a single
implementation — see ARCHITECTURE.md Section 6 and IMPLEMENTATION_ROADMAP.md
item 13. The verification strategy itself (LLM-based check vs. programmatic
span-matching) is an open architectural risk (ARCHITECTURE.md Section 16) to
be resolved with a prototype, not decided here.
"""

from citation_verification.types import VerificationRequest, VerificationResult

__all__ = ["VerificationRequest", "VerificationResult"]
