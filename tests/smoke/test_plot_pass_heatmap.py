"""Smoke tests for plot_pass_heatmap (T016, T020)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def setup_config(fixture_data_root: Path):
    lpf.analytics.configure(data_root=fixture_data_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()


def test_plot_pass_heatmap_fixture_returns_figure() -> None:
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
        rival="away-fc",
        fecha="2026-06-10",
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


def test_plot_pass_heatmap_tournament_returns_figure() -> None:
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "club-tournament"
        assert result["matches_aggregated"] >= 2
        assert result["kind"] == "passes"
    finally:
        plt.close(result["figure"])
