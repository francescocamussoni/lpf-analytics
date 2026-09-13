"""Coverage types and helpers for ``lpf.core``.

``Coverage`` represents the scraping completeness of a single match event
file as declared by the ingesta domain.  ``CoverageSummary`` aggregates
individual coverage values across a set of matches.

Design notes
------------
- The ingesta writes three values into every delivery document:
  ``complete``, ``partial`` or ``missing``.
- ``unknown`` is **derived by the analytics domain** and is never written
  by the ingesta.  It represents two situations:
    1. The delivery document does not contain a ``coverage`` field.
    2. The file's path does not match the canonical layout, so the
       analytics domain cannot even attempt to read it (research.md R4).
  ``unknown`` MUST NOT be treated as equivalent to ``complete`` (FR-014c).
- Existence is NOT checked in this module; that responsibility belongs to
  the consumers (``lpf.analytics.data.loader``).
- All symbols use only the standard library — no third-party deps in
  ``lpf.core``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

# ---------------------------------------------------------------------------
# Coverage enum
# ---------------------------------------------------------------------------

class Coverage(str, Enum):
    """Completeness status of a match event file.

    Values written by the ingesta domain:

    ``complete``
        The event series covers the full match according to the source.
    ``partial``
        The series is incomplete; ``coverage_reason`` explains why.
    ``missing``
        No event series was obtained for this match.

    Value derived by the analytics domain:

    ``unknown``
        The file does not declare a ``coverage`` field, or its path does
        not conform to the canonical layout.  MUST NOT be equated with
        ``complete`` (FR-014c, data-model.md §Coverage).
    """

    complete = "complete"
    partial  = "partial"
    missing  = "missing"
    unknown  = "unknown"


# ---------------------------------------------------------------------------
# CoverageSummary
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CoverageSummary:
    """Aggregated coverage across a set of match files.

    Attributes
    ----------
    complete:
        Matches with full event coverage.
    partial:
        Matches with incomplete event coverage.
    missing:
        Matches with no event series.
    unknown:
        Matches without a ``coverage`` declaration or with a
        non-canonical path.
    total:
        Always equals ``complete + partial + missing + unknown``.

    Notes
    -----
    ``total == 1`` for single-match results (e.g. ``PassStatsDict``).
    A result is "full coverage" only when ``complete == total``.
    """

    complete: int
    partial:  int
    missing:  int
    unknown:  int
    total:    int

    def __post_init__(self) -> None:
        expected = self.complete + self.partial + self.missing + self.unknown
        if self.total != expected:
            raise ValueError(
                f"CoverageSummary.total ({self.total}) must equal "
                f"complete + partial + missing + unknown ({expected})."
            )
        for field, value in (
            ("complete", self.complete),
            ("partial",  self.partial),
            ("missing",  self.missing),
            ("unknown",  self.unknown),
            ("total",    self.total),
        ):
            if value < 0:
                raise ValueError(
                    f"CoverageSummary.{field} must be >= 0, got {value}."
                )


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def read_coverage(document: dict[str, Any]) -> Coverage:
    """Read the ``coverage`` field from a delivery document.

    Parameters
    ----------
    document:
        Parsed delivery document (top-level dict of a ``*.events.json`` file).

    Returns
    -------
    Coverage
        The coverage value declared in the document, or
        :attr:`Coverage.unknown` when the field is absent or holds an
        unrecognised string.

    Notes
    -----
    The ingesta always writes one of ``complete``, ``partial`` or
    ``missing``.  Any other value (including absence) maps to ``unknown``
    so that the analytics domain can always produce a well-typed result
    without raising an exception on legacy or malformed files.
    """
    raw = document.get("coverage")
    if raw is None:
        return Coverage.unknown
    try:
        return Coverage(raw)
    except ValueError:
        return Coverage.unknown


def aggregate_coverage(coverages: list[Coverage]) -> CoverageSummary:
    """Build a :class:`CoverageSummary` from a list of per-match values.

    Parameters
    ----------
    coverages:
        One :class:`Coverage` value per match included in the scope.
        An empty list is valid and produces a zero-total summary.

    Returns
    -------
    CoverageSummary
        Counts by category; ``total`` equals ``len(coverages)``.

    Examples
    --------
    >>> from lpf.core.coverage import Coverage, aggregate_coverage
    >>> cs = aggregate_coverage([Coverage.complete, Coverage.partial, Coverage.unknown])
    >>> cs.total
    3
    >>> cs.complete
    1
    """
    counts = {c: 0 for c in Coverage}
    for cov in coverages:
        counts[cov] += 1
    return CoverageSummary(
        complete=counts[Coverage.complete],
        partial=counts[Coverage.partial],
        missing=counts[Coverage.missing],
        unknown=counts[Coverage.unknown],
        total=len(coverages),
    )
