"""Content Generation activity.

Produces summaries, key terms, flashcards, and quiz questions from a
source's chunks via the shared llm_gateway interface, then verifies each
output via the shared citation_verification interface before persisting it.
See IMPLEMENTATION_ROADMAP.md, Tier 4, item 14.
"""
