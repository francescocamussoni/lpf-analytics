"""Smoke tests for plot_pass_heatmap (T016, T020)."""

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


def test_plot_pass_heatmap_fixture_returns_figure() -> None:
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "club-match"
        assert result["kind"] == "passes"
        assert result["bins_x"] == 6
        assert result["bins_y"] == 5
        assert result["total_passes"] == 9
        assert result["sin_ubicacion"] == 1
        assert result["cobertura_incompleta"] is False
    finally:
        plt.close(result["figure"])


def test_plot_pass_heatmap_tournament_returns_figure(tmp_path: Path) -> None:
    configure_matches(tmp_path, "ph_complete", "ph_visitor")
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "club-tournament"
        assert result["matches_aggregated"] >= 2
        assert result["kind"] == "passes"
    finally:
        plt.close(result["figure"])
