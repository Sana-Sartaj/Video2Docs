from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Citation:
    """A pointer back to the chunk (DATABASE.md `chunks` table) a generated
    claim is grounded in."""

    chunk_id: int
    snippet: str


@dataclass(frozen=True)
class GenerationResult:
    content: str
    citations: list[Citation]
    input_tokens: int
    output_tokens: int
    model: str


class LLMProvider(Protocol):
    """Implemented by each concrete provider adapter (Claude, fallback provider).

    Task types (e.g. "chat", "flashcard", "quiz") let the router in
    ARCHITECTURE.md Section 6 pick a cheaper/faster model for low-stakes
    generation and a stronger model for grounded chat — that routing policy
    is feature work, this Protocol only fixes the call shape every adapter
    must satisfy.
    """

    async def generate(
        self, prompt: str, context: list[str], task_type: str
    ) -> GenerationResult: ...
