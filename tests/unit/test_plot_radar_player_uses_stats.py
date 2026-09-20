"""Plot consumes the same axes as analyze_radar_player (no second aggregation)."""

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


def test_plot_radar_player_reuses_analyze_axes():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    stats = lpf.analytics.analyze_radar_player(
        "home-fc",
        torneo="player-radar-torneo",
        jugador="R. Striker",
    )
    viz = lpf.analytics.plot_radar_player(
        "home-fc",
        torneo="player-radar-torneo",
        jugador="R. Striker",
    )
    assert viz["axes"] == stats["axes"]
    plt.close(viz["figure"])
