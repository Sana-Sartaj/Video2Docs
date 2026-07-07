"""Module boundary package.

Each subpackage owns a distinct set of DATABASE.md tables and a distinct API
surface, per IMPLEMENTATION_ROADMAP.md. They are kept as separate Python
packages within this one FastAPI app (a modular monolith, not a microservices
mesh — see ARCHITECTURE.md Section 1) so that any one of them could be
extracted into its own deployable later without a rewrite.

Cross-module imports should go through a module's public interface, not its
internals — treat these as if they were separate services, even though they
currently run in the same process.
"""
