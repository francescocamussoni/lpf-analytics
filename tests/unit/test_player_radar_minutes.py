"""Minutes, threshold, GK, and two-club split for player radar."""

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


def test_short_minutes_raises():
    with pytest.raises(ValueError, match="muestra insuficiente"):
        lpf.analytics.analyze_radar_player(
            "home-fc",
            torneo="player-radar-torneo",
            jugador="R. Short",
        )


def test_goalkeeper_raises():
    with pytest.raises(ValueError, match="arquero"):
        lpf.analytics.analyze_radar_player(
            "home-fc",
            torneo="player-radar-torneo",
            jugador="R. Keeper",
        )


def test_eligible_striker_has_club_minutes():
    stats = lpf.analytics.analyze_radar_player(
        "home-fc",
        torneo="player-radar-torneo",
        jugador="R. Striker",
    )
    assert stats["minutes"] >= 400
    assert stats["equipo"] == "home-fc"
    assert stats["position_group"] == "delantero"


def test_mover_away_spell_below_threshold():
    with pytest.raises(ValueError, match="muestra insuficiente"):
        lpf.analytics.analyze_radar_player(
            "away-fc",
            torneo="player-radar-torneo",
            jugador="R. Mover",
        )


def test_mover_home_spell_counts_only_home():
    stats = lpf.analytics.analyze_radar_player(
        "home-fc",
        torneo="player-radar-torneo",
        jugador="R. Mover",
    )
    assert stats["minutes"] >= 400
    assert stats["minutes"] < 540  # does not add the 90 away minutes
