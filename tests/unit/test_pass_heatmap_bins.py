"""US3: configurable heatmap bins (T021)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics
from lpf.analytics.viz.style import HEATMAP_BINS_X, HEATMAP_BINS_Y


@pytest.fixture(autouse=True)
def _configure_fixtures(fixture_data_root: Path) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def _cruce(**kwargs: object) -> dict:
    params: dict = {
        "torneo": "pass-heatmap-torneo",
        "rival": "away-fc",
        "fecha": "2026-06-10",
    }
    params.update(kwargs)
    return lpf.analytics.plot_pass_heatmap("home-fc", **params)


def test_default_bins_are_six_by_five() -> None:
    result = _cruce()
    try:
        assert result["bins_x"] == HEATMAP_BINS_X == 6
        assert result["bins_y"] == HEATMAP_BINS_Y == 5
    finally:
        _close(result)


def test_other_grid_keeps_total_passes() -> None:
    default = _cruce()
    other = _cruce(bins_x=8, bins_y=4)
    try:
        assert default["total_passes"] == other["total_passes"]
        assert other["bins_x"] == 8
        assert other["bins_y"] == 4
        assert default["bins_x"] == 6
        assert default["bins_y"] == 5
    finally:
        _close(default)
        _close(other)


def test_bins_zero_raises() -> None:
    with pytest.raises(ValueError, match="bins_x"):
        _cruce(bins_x=0, bins_y=5)


def test_bins_not_int_raises() -> None:
    with pytest.raises(ValueError, match="bins_y"):
        _cruce(bins_x=6, bins_y=5.5)  # type: ignore[arg-type]
