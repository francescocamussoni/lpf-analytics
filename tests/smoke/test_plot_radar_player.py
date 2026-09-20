"""Smoke test for plot_radar_player."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def setup_config(fixture_data_root: Path):
    lpf.analytics.configure(data_root=fixture_data_root)
    DataLoader.get_instance().clear_cache()
    yield
    DataLoader.get_instance().clear_cache()


def test_plot_radar_player_returns_figure():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    result = lpf.analytics.plot_radar_player(
        "home-fc",
        torneo="player-radar-torneo",
        jugador="R. Striker",
    )
    assert result["figure"] is not None
    assert result["minutes"] >= 400
    assert result["axes"]
    plt.close(result["figure"])
