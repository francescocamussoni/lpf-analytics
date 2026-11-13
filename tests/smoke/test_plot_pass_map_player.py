"""Smoke tests for plot_pass_map_player (T015)."""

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
    configure_matches(tmp_path, 'pm_complete')


def test_plot_pass_map_player_returns_figure() -> None:
    result = lpf.analytics.plot_pass_map_player(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
        jugador="player-pass-map-001",
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "player-match"
        assert result["jugador_id"] == "player-pass-map-001"
        assert result["total_passes"] == 2
        assert result["legend"]["completados"] == 1
        assert result["legend"]["fallidos"] == 1
        assert result["sin_ubicacion"] == 2
    finally:
        plt.close(result["figure"])
