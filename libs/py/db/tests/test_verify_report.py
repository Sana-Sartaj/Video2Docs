"""Unit tests for the VerificationReport DTO — no database needed."""

from db.verify import EXPECTED_PARTITIONED, EXPECTED_TABLES, VerificationReport


def test_empty_report_is_ok() -> None:
    report = VerificationReport()
    assert report.ok
    assert report.problems() == []


def test_any_finding_flips_ok() -> None:
    assert not VerificationReport(missing_tables=["users"]).ok
    assert not VerificationReport(missing_extensions=["vector"]).ok
    assert not VerificationReport(unpartitioned_tables=["usage_events"]).ok
    assert not VerificationReport(revision_problem="applied 0006 != head 0007").ok


def test_problems_are_human_readable_and_complete() -> None:
    report = VerificationReport(
        missing_tables=["users"],
        missing_extensions=["vector"],
        unpartitioned_tables=["usage_events"],
        revision_problem="applied 0006 != head 0007",
    )
    problems = report.problems()
    assert len(problems) == 4
    assert "missing table: users" in problems
    assert "missing extension: vector" in problems
    assert "table not partitioned: usage_events" in problems
    assert "revision: applied 0006 != head 0007" in problems


def test_contract_covers_all_23_blueprint_tables() -> None:
    assert len(EXPECTED_TABLES) == 23  # BLUEPRINT.md Section 5
    assert EXPECTED_PARTITIONED < EXPECTED_TABLES
