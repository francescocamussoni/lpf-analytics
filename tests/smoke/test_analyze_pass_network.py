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
        anio=2026, torneo="apertura",
    )
    assert len(stats["nodes"]) > 0
    assert stats["matches_aggregated"] == 1
    assert len(stats["top_connections"]) > 0
    assert stats["top_connections"][0][2] >= 1
    assert stats["betweenness_centrality"]
    assert 0.0 <= stats["centralisation_index"] <= 1.0
    assert "figure" not in stats


def test_analyze_pass_network_is_stats_not_figure():
    stats = lpf.analytics.analyze_pass_network(
        equipo="home-team",
        partidos=["test_match_001"],
        anio=2026, torneo="apertura",
    )
    assert set(stats) >= {
        "nodes",
        "top_connections",
        "betweenness_centrality",
        "centralisation_index",
        "matches_aggregated",
        "coverage",
    }
    assert "figure" not in stats
    assert "n_edges" not in stats
    assert "umbral" not in stats


def test_analyze_pass_network_multi_match_aggregation():
    stats = lpf.analytics.analyze_pass_network(
        equipo="home-team",
        partidos=["test_match_001", "test_match_002"],
        anio=2026, torneo="apertura",
    )
    assert stats["matches_aggregated"] == 2
    assert stats["top_connections"][0][2] == 2


def test_analyze_pass_network_empty_partidos_raises():
    with pytest.raises(ValueError, match="partidos"):
        lpf.analytics.analyze_pass_network(equipo="home-team", partidos=[])


def test_analyze_pass_network_signature_stays_match_ids() -> None:
    import inspect

    params = inspect.signature(lpf.analytics.analyze_pass_network).parameters
    assert "partidos" in params
    assert "equipo" in params
    assert "umbral" not in params
    assert "rival" not in params
    assert "fecha" not in params
    assert "figure" not in params
