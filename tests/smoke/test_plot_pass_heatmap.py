"""Smoke tests for plot_pass_heatmap."""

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


def test_plot_pass_heatmap_tournament_scope():
    fig, stats = lpf.analytics.plot_pass_heatmap(
        equipo="home-team",
        torneo="test-torneo",
    )
    assert fig is not None
    assert stats["total_passes"] == 4
    assert stats["scope"] == "tournament"
    assert 0.0 <= stats["peak_zone_x"] <= 120.0
    assert 0.0 <= stats["peak_zone_y"] <= 80.0
    plt.close(fig)


def test_plot_pass_heatmap_match_scope():
    fig, stats = lpf.analytics.plot_pass_heatmap(
        equipo="home-team",
        partido="test_match_001",
        torneo="test-torneo",
    )
    assert fig is not None
    assert stats["total_passes"] == 2
    assert stats["scope"] == "match"
    assert 0.0 <= stats["peak_zone_x"] <= 120.0
    assert 0.0 <= stats["peak_zone_y"] <= 80.0
    plt.close(fig)


def test_plot_pass_heatmap_neither_selector_raises():
    with pytest.raises(ValueError, match="torneo or partido"):
        lpf.analytics.plot_pass_heatmap(equipo="home-team")


def test_plot_pass_heatmap_mismatched_torneo_raises():
    with pytest.raises(FileNotFoundError, match="does not involve"):
        lpf.analytics.plot_pass_heatmap(
            equipo="home-team",
            torneo="nonexistent-torneo",
            partido="test_match_001",
        )
