"""Smoke tests for plot_shot_map_vs_rival (T021)."""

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
    configure_matches(tmp_path, 'sm_complete')


def test_plot_shot_map_vs_rival_returns_figure() -> None:
    result = lpf.analytics.plot_shot_map_vs_rival(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
    )
    try:
        assert result["figure"] is not None
        assert result["scope"] == "match-vs-rival"
        assert result["sin_ubicacion"] == 1
        assert result["scores"]["score_home"] == 2
    finally:
        plt.close(result["figure"])
