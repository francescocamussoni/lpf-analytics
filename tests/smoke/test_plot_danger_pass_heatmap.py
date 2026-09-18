"""Smoke tests for plot_danger_pass_heatmap (T029)."""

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


def test_plot_danger_pass_heatmap_fixture_returns_figure() -> None:
    result = lpf.analytics.plot_danger_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
        rival="away-fc",
        fecha="2026-06-10",
    )
    try:
        assert result["figure"] is not None
        assert result["kind"] == "danger_passes"
        assert result["scope"] == "club-match"
        assert result["total_passes"] == 2
    finally:
        plt.close(result["figure"])


def test_plot_danger_pass_heatmap_tournament_returns_figure() -> None:
    result = lpf.analytics.plot_danger_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
    )
    try:
        assert result["figure"] is not None
        assert result["kind"] == "danger_passes"
        assert result["scope"] == "club-tournament"
        assert result["matches_aggregated"] >= 2
    finally:
        plt.close(result["figure"])
