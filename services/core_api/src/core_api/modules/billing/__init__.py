"""Billing & Entitlement module.

Owns the `plans`, `subscriptions`, and `usage_events` tables
(DATABASE.md Sections 2.1, 2.3, 2.20). Enforces usage-metered quotas per
PRD.md Section 16, item 7. See IMPLEMENTATION_ROADMAP.md, Tier 1, item 6.
"""
