"""Workspace & Library module.

Owns the `workspaces`, `folders`, `tags`, and `source_item_tags` tables
(DATABASE.md Sections 2.4, 2.5, 2.6, 2.8). Also serves cross-resource search
and library listing (reads, does not own, `source_items`).
See IMPLEMENTATION_ROADMAP.md, Tier 2, item 7.
"""
