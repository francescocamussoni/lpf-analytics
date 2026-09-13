"""Smoke tests for plot_pass_network."""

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


def test_plot_pass_network_single_match():
    fig, stats = lpf.analytics.plot_pass_network(
        equipo="home-team",
        partidos=["test_match_001"],
        torneo="test-torneo",
    )
    assert fig is not None
    assert len(stats["nodes"]) > 0
    assert stats["matches_aggregated"] == 1
    assert len(stats["top_connections"]) > 0
    assert stats["top_connections"][0][2] >= 1
    assert stats["betweenness_centrality"]
    plt.close(fig)


def test_plot_pass_network_multi_match_aggregation():
    fig, stats = lpf.analytics.plot_pass_network(
        equipo="home-team",
        partidos=["test_match_001", "test_match_002"],
        torneo="test-torneo",
    )
    assert stats["matches_aggregated"] == 2
    assert stats["top_connections"][0][2] == 2
    plt.close(fig)


def test_plot_pass_network_empty_partidos_raises():
    with pytest.raises(ValueError, match="partidos"):
        lpf.analytics.plot_pass_network(equipo="home-team", partidos=[])
