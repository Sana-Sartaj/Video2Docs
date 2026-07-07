from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VerificationRequest:
    claim: str
    cited_chunk_ids: list[int]


@dataclass(frozen=True)
class VerificationResult:
    grounded: bool
    reason: str | None = None


class CitationVerifier(Protocol):
    """A claim is only shown to a user once this returns grounded=True.

    Any claim that fails verification must be regenerated or dropped by the
    caller (never silently persisted) — see DATABASE.md Section 2.10's
    `grounded` flag and PRD.md's non-negotiable grounding requirement.
    """

    async def verify(self, request: VerificationRequest) -> VerificationResult: ...
