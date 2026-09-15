"""Smoke tests for plot_shot_map_vs_rival (T021)."""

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


def test_plot_shot_map_vs_rival_returns_figure() -> None:
    result = lpf.analytics.plot_shot_map_vs_rival(
        "home-fc",
        torneo="shot-map-torneo",
        rival="away-fc",
        fecha="2026-04-10",
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "match-vs-rival"
        assert result["sin_ubicacion"] == 1
        assert result["scores"]["score_home"] == 2
    finally:
        plt.close(result["figure"])
