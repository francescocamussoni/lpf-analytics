"""Tests for ``lpf.core.coverage``.

Covers the Coverage enum, CoverageSummary invariants, read_coverage()
(including absent-field → unknown) and aggregate_coverage().

Relates to T013 and FR-014c (unknown must not be treated as complete).
"""

from __future__ import annotations

import pytest

from lpf.core.coverage import (
    Coverage,
    CoverageSummary,
    aggregate_coverage,
    read_coverage,
)

# ---------------------------------------------------------------------------
# Coverage enum
# ---------------------------------------------------------------------------

class TestCoverageEnum:
    def test_all_four_values_exist(self) -> None:
        assert Coverage.complete
        assert Coverage.partial
        assert Coverage.missing
        assert Coverage.unknown

    def test_string_values(self) -> None:
        assert Coverage.complete.value == "complete"
        assert Coverage.partial.value  == "partial"
        assert Coverage.missing.value  == "missing"
        assert Coverage.unknown.value  == "unknown"

    def test_unknown_is_not_complete(self) -> None:
        """FR-014c: unknown MUST NOT be treated as equivalent to complete."""
        assert Coverage.unknown != Coverage.complete

    def test_is_str_subclass(self) -> None:
        """Coverage values can be compared with plain strings."""
        assert Coverage.complete == "complete"
        assert Coverage.unknown  == "unknown"


# ---------------------------------------------------------------------------
# read_coverage()
# ---------------------------------------------------------------------------

class TestReadCoverage:
    def test_complete_document(self) -> None:
        assert read_coverage({"coverage": "complete"}) == Coverage.complete

    def test_partial_document(self) -> None:
        assert read_coverage({"coverage": "partial"}) == Coverage.partial

    def test_missing_document(self) -> None:
        assert read_coverage({"coverage": "missing"}) == Coverage.missing

    def test_absent_field_returns_unknown(self) -> None:
        """data-model.md: absent coverage field → unknown."""
        assert read_coverage({}) == Coverage.unknown

    def test_unrecognised_string_returns_unknown(self) -> None:
        assert read_coverage({"coverage": "bogus"}) == Coverage.unknown

    def test_none_value_returns_unknown(self) -> None:
        assert read_coverage({"coverage": None}) == Coverage.unknown

    def test_does_not_raise_on_unexpected_input(self) -> None:
        """read_coverage must never raise, regardless of document content."""
        assert read_coverage({"coverage": 42})   == Coverage.unknown  # type: ignore[arg-type]
        assert read_coverage({"coverage": []})   == Coverage.unknown  # type: ignore[arg-type]
        assert read_coverage({"coverage": True}) == Coverage.unknown  # type: ignore[arg-type]

    def test_extra_fields_are_ignored(self) -> None:
        doc: dict[str, object] = {
            "coverage": "complete",
            "coverage_reason": None,
            "events": [],
            "source_match_id": "abc",
        }
        assert read_coverage(doc) == Coverage.complete


# ---------------------------------------------------------------------------
# CoverageSummary
# ---------------------------------------------------------------------------

class TestCoverageSummary:
    def test_valid_construction(self) -> None:
        cs = CoverageSummary(complete=2, partial=1, missing=0, unknown=1, total=4)
        assert cs.complete == 2
        assert cs.partial  == 1
        assert cs.missing  == 0
        assert cs.unknown  == 1
        assert cs.total    == 4

    def test_total_mismatch_raises(self) -> None:
        with pytest.raises(ValueError, match="total"):
            CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=99)

    def test_negative_field_raises(self) -> None:
        with pytest.raises(ValueError):
            CoverageSummary(complete=-1, partial=0, missing=0, unknown=0, total=-1)

    def test_zero_total_is_valid(self) -> None:
        cs = CoverageSummary(complete=0, partial=0, missing=0, unknown=0, total=0)
        assert cs.total == 0

    def test_frozen(self) -> None:
        cs = CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1)
        with pytest.raises((AttributeError, TypeError)):
            cs.complete = 99  # type: ignore[misc]

    def test_full_coverage_check_pattern(self) -> None:
        """A result is full coverage only when complete == total."""
        cs_full    = CoverageSummary(complete=3, partial=0, missing=0, unknown=0, total=3)
        cs_partial = CoverageSummary(complete=2, partial=1, missing=0, unknown=0, total=3)
        assert cs_full.complete    == cs_full.total
        assert cs_partial.complete != cs_partial.total


# ---------------------------------------------------------------------------
# aggregate_coverage()
# ---------------------------------------------------------------------------

class TestAggregateCoverage:
    def test_empty_list(self) -> None:
        cs = aggregate_coverage([])
        assert cs.total    == 0
        assert cs.complete == 0
        assert cs.partial  == 0
        assert cs.missing  == 0
        assert cs.unknown  == 0

    def test_single_complete(self) -> None:
        cs = aggregate_coverage([Coverage.complete])
        assert cs.complete == 1
        assert cs.total    == 1

    def test_single_unknown(self) -> None:
        cs = aggregate_coverage([Coverage.unknown])
        assert cs.unknown == 1
        assert cs.total   == 1

    def test_mixed_values(self) -> None:
        coverages = [
            Coverage.complete,
            Coverage.complete,
            Coverage.partial,
            Coverage.missing,
            Coverage.unknown,
        ]
        cs = aggregate_coverage(coverages)
        assert cs.complete == 2
        assert cs.partial  == 1
        assert cs.missing  == 1
        assert cs.unknown  == 1
        assert cs.total    == 5

    def test_total_equals_input_length(self) -> None:
        for n in (0, 1, 5, 10):
            coverages = [Coverage.complete] * n
            cs = aggregate_coverage(coverages)
            assert cs.total == n

    def test_all_unknown(self) -> None:
        cs = aggregate_coverage([Coverage.unknown] * 3)
        assert cs.unknown  == 3
        assert cs.complete == 0
        assert cs.total    == 3

    def test_total_invariant_always_satisfied(self) -> None:
        """The invariant complete + partial + missing + unknown == total."""
        import random
        rng = random.Random(42)
        for _ in range(20):
            coverages = rng.choices(list(Coverage), k=rng.randint(0, 15))
            cs = aggregate_coverage(coverages)
            assert cs.complete + cs.partial + cs.missing + cs.unknown == cs.total
