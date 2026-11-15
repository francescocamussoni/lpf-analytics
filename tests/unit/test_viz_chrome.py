"""Shared header, footer, and coverage helpers."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from lpf.analytics.viz.chrome import (
    cobertura_incompleta,
    league_line,
    stamp_incomplete_coverage,
    stamp_unlocated,
)
from lpf.analytics.viz.style import COVERAGE_INCOMPLETE_LABEL, LEAGUE_NAME
from lpf.core.coverage import Coverage, CoverageSummary


def test_league_line_appends_a_four_digit_year() -> None:
    assert league_line(2025) == f"{LEAGUE_NAME} — 2025"
    assert league_line("2026") == f"{LEAGUE_NAME} — 2026"
    assert league_line(None) == LEAGUE_NAME
    assert league_line("26") == LEAGUE_NAME


def test_cobertura_incompleta_is_false_only_for_a_complete_match() -> None:
    complete = CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1)
    partial = CoverageSummary(complete=0, partial=1, missing=0, unknown=0, total=1)
    assert cobertura_incompleta(complete) is False
    assert cobertura_incompleta(partial) is True


def test_unlocated_stamp_draws_nothing_when_the_count_is_zero() -> None:
    fig, ax = plt.subplots()
    stamp_unlocated(ax, 0)
    assert len(ax.texts) == 0
    stamp_incomplete_coverage(ax)
    assert COVERAGE_INCOMPLETE_LABEL in {text.get_text() for text in ax.texts}
    plt.close(fig)
    assert Coverage.complete is not None
