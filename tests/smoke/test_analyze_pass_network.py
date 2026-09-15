"""Smoke tests for analyze_pass_network."""

from __future__ import annotations

from pathlib import Path

import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def setup_config(fixture_data_root: Path):
    lpf.analytics.configure(data_root=fixture_data_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()


def test_analyze_pass_network_single_match():
    stats = lpf.analytics.analyze_pass_network(
        equipo="home-team",
        partidos=["test_match_001"],
        torneo="test-torneo",
    )
    assert len(stats["nodes"]) > 0
    assert stats["matches_aggregated"] == 1
    assert len(stats["top_connections"]) > 0
    assert stats["top_connections"][0][2] >= 1
    assert stats["betweenness_centrality"]


def test_analyze_pass_network_multi_match_aggregation():
    stats = lpf.analytics.analyze_pass_network(
        equipo="home-team",
        partidos=["test_match_001", "test_match_002"],
        torneo="test-torneo",
    )
    assert stats["matches_aggregated"] == 2
    assert stats["top_connections"][0][2] == 2


def test_analyze_pass_network_empty_partidos_raises():
    with pytest.raises(ValueError, match="partidos"):
        lpf.analytics.analyze_pass_network(equipo="home-team", partidos=[])
