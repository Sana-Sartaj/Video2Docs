"""Notification module.

Owns the `notifications` table (DATABASE.md Section 2.21). Subscribes to
`source.ready`, `source.failed`, `review.due`, and `quota.warning` events —
built against the event contract, not the emitting module's internals.
See IMPLEMENTATION_ROADMAP.md, Tier 6, item 18.
"""
