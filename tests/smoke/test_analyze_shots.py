"""Smoke tests for analyze_shots."""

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


def test_analyze_shots_team_scope():
    stats = lpf.analytics.analyze_shots(equipo="home-team")
    assert stats["total_shots"] >= 0
    assert stats["scope"] == "team"
    assert stats["jugador_id"] is None
    assert stats["jugador_name"] is None
    assert stats["xg_sum"] >= 0.0


def test_analyze_shots_tournament_scope():
    stats = lpf.analytics.analyze_shots(
        equipo="home-team",
        anio=2026, torneo="apertura",
    )
    assert stats["scope"] == "tournament"
    assert stats["total_shots"] >= 0


def test_analyze_shots_match_scope():
    stats = lpf.analytics.analyze_shots(
        equipo="home-team",
        anio=2026, torneo="apertura",
        partido="test_match_001",
        xg_model=None,
    )
    assert stats["scope"] == "match"
    assert stats["total_shots"] == 2
    assert stats["goals"] == 1


def test_analyze_shots_unknown_equipo_raises():
    with pytest.raises(FileNotFoundError, match="Unknown equipo"):
        lpf.analytics.analyze_shots(equipo="nonexistent-fc")


def test_analyze_shots_player_scope_by_id():
    stats = lpf.analytics.analyze_shots(
        equipo="home-team",
        anio=2026, torneo="apertura",
        partido="test_match_001",
        jugador="player-home-004",
    )
    assert stats["scope"] == "player-match"
    assert stats["jugador_id"] == "player-home-004"
    assert stats["total_shots"] == 1
    assert stats["goals"] == 1
