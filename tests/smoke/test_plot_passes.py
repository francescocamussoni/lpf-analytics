"""Smoke tests for plot_passes."""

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


def test_plot_passes_returns_figure_and_stats():
    fig, stats = lpf.analytics.plot_passes(
        equipo="home-team",
        partido="test_match_001",
        torneo="test-torneo",
    )
    assert fig is not None
    assert stats["total_passes"] == 2
    assert 0.0 <= stats["completion_rate"] <= 1.0
    assert stats["avg_length_yards"] >= 0.0
    assert stats["progressive_passes"] >= 0
    assert stats["jugador_id"] is None
    plt.close(fig)


def test_plot_passes_missing_partido_raises():
    with pytest.raises(ValueError, match="partido"):
        lpf.analytics.plot_passes(equipo="home-team")


def test_plot_passes_completion_rate_bounds():
    fig, stats = lpf.analytics.plot_passes(
        equipo="home-team",
        partido="test_match_001",
        torneo="test-torneo",
    )
    assert 0.0 <= stats["completion_rate"] <= 1.0
    assert stats["completed"] <= stats["total_passes"]
    plt.close(fig)


def test_plot_passes_player_scope_by_id():
    fig, stats = lpf.analytics.plot_passes(
        equipo="home-team",
        partido="test_match_001",
        torneo="test-torneo",
        jugador="player-home-001",
    )
    assert stats["total_passes"] == 1
    assert stats["jugador_id"] == "player-home-001"
    plt.close(fig)
