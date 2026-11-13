"""Smoke tests for plot_shot_map_player (T026)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'sm_complete', 'sm_partial', 'sm_visitor')


def test_plot_shot_map_player_returns_figure() -> None:
    result = lpf.analytics.plot_shot_map_player(
        "home-fc",
        anio=2026, torneo="apertura",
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
