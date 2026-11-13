"""Smoke tests for analyze_radar."""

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


def test_analyze_radar_returns_stats():
    stats = lpf.analytics.analyze_radar(
        torneo="apertura",
        anio=2026,
        equipo="home-team",
    )
    assert stats["torneo"] == "apertura"
    assert len(stats["metric_names"]) == 8
    assert "home-team" in stats["metrics"]
    assert "away-team" in stats["metrics"]


def test_analyze_radar_metric_names_count():
    stats = lpf.analytics.analyze_radar(torneo="apertura", anio=2026)
    assert len(stats["metric_names"]) == 8


def test_analyze_radar_unknown_torneo_raises():
    with pytest.raises(FileNotFoundError, match="Unknown torneo"):
        lpf.analytics.analyze_radar(torneo="nonexistent-torneo", anio=2026)


def test_analyze_radar_metric_values_are_numeric():
    stats = lpf.analytics.analyze_radar(torneo="apertura", anio=2026, equipo="home-team")
    for team_metrics in stats["metrics"].values():
        for metric_name in stats["metric_names"]:
            value = team_metrics[metric_name]
            assert isinstance(value, (int, float))
