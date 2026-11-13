"""Smoke tests for analyze_passes."""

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


def test_analyze_passes_returns_stats():
    stats = lpf.analytics.analyze_passes(
        equipo="home-team",
        partido="test_match_001",
        anio=2026, torneo="apertura",
    )
    assert stats["total_passes"] == 2
    assert 0.0 <= stats["completion_rate"] <= 1.0
    assert stats["avg_length_m"] >= 0.0
    assert stats["progressive_passes"] >= 0
    assert stats["jugador_id"] is None


def test_analyze_passes_missing_partido_raises():
    with pytest.raises(ValueError, match="partido"):
        lpf.analytics.analyze_passes(equipo="home-team")


def test_analyze_passes_completion_rate_bounds():
    stats = lpf.analytics.analyze_passes(
        equipo="home-team",
        partido="test_match_001",
        anio=2026, torneo="apertura",
    )
    assert 0.0 <= stats["completion_rate"] <= 1.0
    assert stats["completed"] <= stats["total_passes"]


def test_analyze_passes_player_scope_by_id():
    stats = lpf.analytics.analyze_passes(
        equipo="home-team",
        partido="test_match_001",
        anio=2026, torneo="apertura",
        jugador="player-home-001",
    )
    assert stats["total_passes"] == 1
    assert stats["jugador_id"] == "player-home-001"


def test_analyze_passes_counts_set_piece_restarts():
    """Pass-map viz excludes restarts; stats still count every pass (T008)."""
    stats = lpf.analytics.analyze_passes(
        equipo="home-fc",
        partido="pm_complete",
        anio=2026, torneo="apertura",
    )
    assert stats["total_passes"] == 7
    assert stats["completed"] >= 1
    assert stats["jugador_id"] is None
