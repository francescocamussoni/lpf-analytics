"""Aggregation of ``CoverageSummary`` (T065 / data-model.md).

``total`` MUST equal ``complete + partial + missing + unknown``.  ``unknown``
MUST NOT be treated as ``complete`` (FR-014c).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lpf.core.coverage import (
    Coverage,
    CoverageSummary,
    aggregate_coverage,
    read_coverage,
)

_EVENTS = Path(__file__).resolve().parents[1] / "fixtures" / "events"
_MIX = _EVENTS / "coverage-mix-torneo" / "alpha-fc" / "beta-fc"


def test_total_equals_sum_of_four_counts() -> None:
    summary = CoverageSummary(
        complete=2, partial=1, missing=3, unknown=4, total=10
    )
    assert summary.total == (
        summary.complete + summary.partial + summary.missing + summary.unknown
    )


def test_total_mismatch_is_rejected() -> None:
    with pytest.raises(ValueError, match="total"):
        CoverageSummary(complete=1, partial=1, missing=0, unknown=0, total=1)


def test_aggregate_mixed_four_categories() -> None:
    summary = aggregate_coverage(
        [
            Coverage.complete,
            Coverage.partial,
            Coverage.missing,
            Coverage.unknown,
        ]
    )
    assert summary == CoverageSummary(
        complete=1, partial=1, missing=1, unknown=1, total=4
    )
    assert summary.total == (
        summary.complete + summary.partial + summary.missing + summary.unknown
    )


def test_aggregate_empty_is_zero_total() -> None:
    summary = aggregate_coverage([])
    assert summary.total == 0
    assert summary.complete == summary.partial == summary.missing == summary.unknown == 0


def test_unknown_is_not_counted_as_complete() -> None:
    summary = aggregate_coverage([Coverage.unknown, Coverage.unknown])
    assert summary.unknown == 2
    assert summary.complete == 0
    assert summary.complete != summary.total


def test_aggregate_canonical_coverage_mix_fixtures() -> None:
    """Four canonical mix files → one count in each bucket, total 4."""
    documents = [
        json.loads(
            (
                _MIX / "2026-03-01" / "cov_complete.events.json"
            ).read_text(encoding="utf-8")
        ),
        json.loads(
            (
                _MIX / "2026-03-02" / "cov_partial.events.json"
            ).read_text(encoding="utf-8")
        ),
        json.loads(
            (
                _MIX / "2026-03-03" / "cov_missing.events.json"
            ).read_text(encoding="utf-8")
        ),
        json.loads(
            (
                _MIX / "2026-03-04" / "cov_no_field.events.json"
            ).read_text(encoding="utf-8")
        ),
    ]
    summary = aggregate_coverage([read_coverage(doc) for doc in documents])
    assert summary.complete == 1
    assert summary.partial == 1
    assert summary.missing == 1
    assert summary.unknown == 1
    assert summary.total == 4
    assert summary.total == (
        summary.complete + summary.partial + summary.missing + summary.unknown
    )
