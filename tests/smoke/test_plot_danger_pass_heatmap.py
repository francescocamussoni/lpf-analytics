"""Smoke tests for plot_danger_pass_heatmap (T029)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'ph_complete')


def test_plot_danger_pass_heatmap_fixture_returns_figure() -> None:
    result = lpf.analytics.plot_danger_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
    )
    try:
        assert result["figure"] is not None
        assert result["kind"] == "danger_passes"
        assert result["scope"] == "club-match"
        assert result["total_passes"] == 2
    finally:
        plt.close(result["figure"])


def test_plot_danger_pass_heatmap_tournament_returns_figure(tmp_path: Path) -> None:
    configure_matches(tmp_path, "ph_complete", "ph_visitor")
    result = lpf.analytics.plot_danger_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
    )
    try:
        assert result["figure"] is not None
        assert result["kind"] == "danger_passes"
        assert result["scope"] == "club-tournament"
        assert result["matches_aggregated"] >= 2
    finally:
        plt.close(result["figure"])
