"""Quickstart scenarios for pass heatmap viz (T040)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import lpf.analytics


@pytest.fixture(autouse=True)
def _configure(fixture_data_root: Path) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def test_quickstart_fixture_default_grid() -> None:
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
        rival="away-fc",
        fecha="2026-06-10",
    )
    try:
        assert result["scope"] == "club-match"
        assert result["kind"] == "passes"
        assert result["bins_x"] == 6 and result["bins_y"] == 5
        assert result["matches_aggregated"] == 1
        assert result["figure"] is not None
    finally:
        _close(result)


def test_quickstart_tournament_and_xor() -> None:
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
    )
    try:
        assert result["scope"] == "club-tournament"
        assert result["matches_aggregated"] >= 2
    finally:
        _close(result)
    with pytest.raises(ValueError):
        lpf.analytics.plot_pass_heatmap(
            "home-fc",
            torneo="pass-heatmap-torneo",
            rival="away-fc",
        )


def test_quickstart_bins_and_danger() -> None:
    default = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
        rival="away-fc",
        fecha="2026-06-10",
    )
    other = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
        rival="away-fc",
        fecha="2026-06-10",
        bins_x=8,
        bins_y=4,
    )
    danger = lpf.analytics.plot_danger_pass_heatmap(
        "home-fc",
        torneo="pass-heatmap-torneo",
        rival="away-fc",
        fecha="2026-06-10",
    )
    try:
        assert other["total_passes"] == default["total_passes"]
        assert other["bins_x"] == 8 and other["bins_y"] == 4
        with pytest.raises(ValueError):
            lpf.analytics.plot_pass_heatmap(
                "home-fc",
                torneo="pass-heatmap-torneo",
                rival="away-fc",
                fecha="2026-06-10",
                bins_x=0,
            )
        assert danger["kind"] == "danger_passes"
        assert danger["total_passes"] <= default["total_passes"]
        assert "PassHeatmapResultDict" in lpf.analytics.__all__
        assert "plot_pass_heatmap" in lpf.analytics.__all__
        assert "plot_danger_pass_heatmap" in lpf.analytics.__all__
    finally:
        _close(default)
        _close(other)
        _close(danger)
