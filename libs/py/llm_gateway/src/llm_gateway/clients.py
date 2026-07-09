"""Provider SDK client factories.

The only place in the codebase where provider SDKs are constructed
(BLUEPRINT.md rule 6). Feature modules receive gateway interfaces, never
these clients directly.
"""

import anthropic
import voyageai

from llm_gateway.config import LLMSettings


class MissingApiKeyError(RuntimeError):
    """Raised at construction time so a misconfigured deployment fails at
    startup, not on the first user request."""


def make_anthropic_client(settings: LLMSettings) -> anthropic.Anthropic:
    if not settings.anthropic_api_key:
        raise MissingApiKeyError("ANTHROPIC_API_KEY is not configured")
    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


def make_async_anthropic_client(settings: LLMSettings) -> anthropic.AsyncAnthropic:
    if not settings.anthropic_api_key:
        raise MissingApiKeyError("ANTHROPIC_API_KEY is not configured")
    return anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)


def make_voyage_client(settings: LLMSettings) -> voyageai.Client:
    if not settings.voyage_api_key:
        raise MissingApiKeyError("VOYAGE_API_KEY is not configured")
    return voyageai.Client(api_key=settings.voyage_api_key)
