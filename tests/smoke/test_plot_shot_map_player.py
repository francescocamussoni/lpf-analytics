"""Smoke tests for plot_shot_map_player (T026)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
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


def test_plot_shot_map_player_returns_figure() -> None:
    result = lpf.analytics.plot_shot_map_player(
        "home-fc",
        torneo="shot-map-torneo",
        jugador="player-home-shooter",
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "player-tournament"
        assert result["jugador_id"] == "player-home-shooter"
        assert result["total_shots"] == 4
        assert isinstance(result["legend"]["goles"], int)
    finally:
        plt.close(result["figure"])
