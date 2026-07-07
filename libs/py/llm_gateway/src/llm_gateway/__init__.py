"""Provider-agnostic LLM interface.

This package defines the *contract* every provider adapter and every caller
(Content Generation, Retrieval/RAG Chat) codes against — see ARCHITECTURE.md
Section 6. Provider routing, cost accounting, and fallback logic are feature
work, not scaffolding, and are deliberately not implemented here yet.
"""

from llm_gateway.types import Citation, GenerationResult, LLMProvider

__all__ = ["Citation", "GenerationResult", "LLMProvider"]
