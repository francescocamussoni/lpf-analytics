"""Smoke tests for plot_radar."""

from __future__ import annotations

from pathlib import Path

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
    plt.close("all")


def test_plot_radar_returns_figure_and_stats():
    fig, stats = lpf.analytics.plot_radar(
        torneo="test-torneo",
        equipo="home-team",
    )
    assert fig is not None
    assert stats["torneo"] == "test-torneo"
    assert len(stats["metric_names"]) == 8
    assert "home-team" in stats["metrics"]
    assert "away-team" in stats["metrics"]
    plt.close(fig)


def test_plot_radar_metric_names_count():
    _, stats = lpf.analytics.plot_radar(torneo="test-torneo")
    assert len(stats["metric_names"]) == 8


def test_plot_radar_unknown_torneo_raises():
    with pytest.raises(FileNotFoundError, match="Unknown torneo"):
        lpf.analytics.plot_radar(torneo="nonexistent-torneo")


def test_plot_radar_metric_values_are_numeric():
    _, stats = lpf.analytics.plot_radar(torneo="test-torneo", equipo="home-team")
    for team_metrics in stats["metrics"].values():
        for metric_name in stats["metric_names"]:
            value = team_metrics[metric_name]
            assert isinstance(value, (int, float))
