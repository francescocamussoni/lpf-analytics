"""Inventory of mixed-coverage event fixtures (T064 / FR-014c, FR-015a).

Canonical files under ``coverage-mix-torneo`` declare ``complete``, ``partial``,
``missing``, or omit the field.  Legacy 3- and 4-segment paths sit beside them
so later aggregation can count non-canonical files as ``unknown``.
"""

from __future__ import annotations

import json
from pathlib import Path

from lpf.core.coverage import Coverage, read_coverage
from lpf.core.paths import (
    is_canonical_layout,
    is_legacy_date_layout,
    is_perspective_without_date,
)

_EVENTS = Path(__file__).resolve().parents[1] / "fixtures" / "events"
_TORNEO = "coverage-mix-torneo"
_CANONICAL = {
    "complete": _EVENTS
    / _TORNEO
    / "alpha-fc"
    / "beta-fc"
    / "2026-03-01"
    / "cov_complete.events.json",
    "partial": _EVENTS
    / _TORNEO
    / "alpha-fc"
    / "beta-fc"
    / "2026-03-02"
    / "cov_partial.events.json",
    "missing": _EVENTS
    / _TORNEO
    / "alpha-fc"
    / "beta-fc"
    / "2026-03-03"
    / "cov_missing.events.json",
    "no_field": _EVENTS
    / _TORNEO
    / "alpha-fc"
    / "beta-fc"
    / "2026-03-04"
    / "cov_no_field.events.json",
}
_FOUR_SEG = (
    _EVENTS / _TORNEO / "alpha-fc" / "beta-fc" / "legacy_four.events.json"
)
_THREE_SEG = _EVENTS / _TORNEO / "2026-03-05" / "legacy_three.events.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _parts_after_events(path: Path) -> tuple[str, ...]:
    return path.relative_to(_EVENTS).parts


def test_canonical_coverage_mix_files_exist() -> None:
    for label, path in _CANONICAL.items():
        assert path.is_file(), f"missing {label} fixture: {path}"
        assert is_canonical_layout(_parts_after_events(path))


def test_canonical_documents_declare_expected_coverage() -> None:
    assert read_coverage(_load(_CANONICAL["complete"])) == Coverage.complete
    assert read_coverage(_load(_CANONICAL["partial"])) == Coverage.partial
    assert _load(_CANONICAL["partial"])["coverage_reason"]
    assert read_coverage(_load(_CANONICAL["missing"])) == Coverage.missing
    assert _load(_CANONICAL["missing"])["events"] == []
    no_field = _load(_CANONICAL["no_field"])
    assert "coverage" not in no_field
    assert read_coverage(no_field) == Coverage.unknown


def test_legacy_three_and_four_segment_trees_exist() -> None:
    assert _FOUR_SEG.is_file()
    assert _THREE_SEG.is_file()
    four_parts = _parts_after_events(_FOUR_SEG)
    three_parts = _parts_after_events(_THREE_SEG)
    assert is_perspective_without_date(four_parts)
    assert is_legacy_date_layout(three_parts)
    assert not is_canonical_layout(four_parts)
    assert not is_canonical_layout(three_parts)
    # Declared complete on disk so path-based unknown is not confused with the field.
    assert read_coverage(_load(_FOUR_SEG)) == Coverage.complete
    assert read_coverage(_load(_THREE_SEG)) == Coverage.complete
