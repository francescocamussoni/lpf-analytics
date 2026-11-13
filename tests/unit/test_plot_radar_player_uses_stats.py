"""Plot consumes the same axes as analyze_radar_player (no second aggregation)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import pytest

import lpf.analytics
from lpf.analytics.data.loader import DataLoader


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'pr_match_001', 'pr_match_002', 'pr_match_003', 'pr_match_004', 'pr_match_005', 'pr_match_006')


def test_plot_radar_player_reuses_analyze_axes():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt

    stats = lpf.analytics.analyze_radar_player(
        "home-fc",
        anio=2026, torneo="apertura",
        jugador="R. Striker",
    )
    viz = lpf.analytics.plot_radar_player(
        "home-fc",
        anio=2026, torneo="apertura",
        jugador="R. Striker",
    )
    assert viz["axes"] == stats["axes"]
    plt.close(viz["figure"])
