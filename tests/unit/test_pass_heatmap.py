"""US1: clipping, palette, orientation, and fixture errors (T009–T010)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.colors import to_hex, to_rgb
from mplsoccer import Pitch

import lpf.analytics
from lpf.analytics.data.opta.qualifiers import to_statsbomb_x, to_statsbomb_y
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.viz.pass_heatmap import PassHeatmap
from lpf.analytics.viz.shot_map import plot_x, plot_y
from lpf.analytics.viz.style import (
    AWAY_COLOR,
    HEATMAP_BINS_X,
    HEATMAP_BINS_Y,
    HOME_COLOR,
    PASS_COMPLETED_COLOR,
    heatmap_club_cmap,
)

_FIXTURE = {
    "torneo": "pass-heatmap-torneo",
    "equipo": "home-fc",
    "rival": "away-fc",
    "fecha": "2026-06-10",
}
_MATCH = {
    "torneo": "pass-heatmap-torneo",
    "equipo": "home-fc",
    "rival": "away-fc",
}


@pytest.fixture(autouse=True)
def _configure_fixtures(fixture_data_root: Path) -> None:
    lpf.analytics.configure(data_root=fixture_data_root)


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def test_open_play_failed_and_completed_count_set_piece_and_rival_out() -> None:
    result = PassHeatmap().fixture(**_FIXTURE)
    try:
        assert result["total_passes"] == 9
        assert result["sin_ubicacion"] == 1
        assert result["kind"] == "passes"
        assert result["scope"] == "club-match"
        assert result["bins_x"] == HEATMAP_BINS_X
        assert result["bins_y"] == HEATMAP_BINS_Y
        assert result["matches_aggregated"] == 1
    finally:
        _close(result)


def test_total_passes_equals_sum_of_cells(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, np.ndarray] = {}
    original = Pitch.bin_statistic

    def spy(self, x, y, *args, **kwargs):  # type: ignore[no-untyped-def]
        stats = original(self, x, y, *args, **kwargs)
        captured["counts"] = np.asarray(stats["statistic"])
        return stats

    monkeypatch.setattr(Pitch, "bin_statistic", spy)
    result = PassHeatmap().fixture(**_FIXTURE)
    try:
        assert int(captured["counts"].sum()) == result["total_passes"]
    finally:
        _close(result)


def test_club_cmap_is_not_home_away_or_pass_outcome() -> None:
    cmap = heatmap_club_cmap("home-fc")
    hot = to_hex(cmap(1.0)[:3])
    primary = team_color("home-fc", "primary").lower()
    assert hot.lower() == primary
    assert to_rgb(cmap(1.0)[:3]) != to_rgb(HOME_COLOR)
    assert to_rgb(cmap(1.0)[:3]) != to_rgb(AWAY_COLOR)
    assert to_rgb(cmap(1.0)[:3]) != to_rgb(PASS_COMPLETED_COLOR)
    result = PassHeatmap().fixture(**_FIXTURE)
    try:
        meshes = [
            coll
            for ax in result["figure"].axes
            for coll in ax.collections
            if hasattr(coll, "get_cmap")
        ]
        assert meshes
        mesh_cmap = meshes[0].get_cmap()
        assert to_hex(mesh_cmap(1.0)[:3]).lower() == primary
    finally:
        _close(result)


def test_home_fixture_mirrors_x(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, list[float]] = {}
    original = Pitch.bin_statistic

    def spy(self, x, y, *args, **kwargs):  # type: ignore[no-untyped-def]
        captured["x"] = [float(value) for value in x]
        captured["y"] = [float(value) for value in y]
        return original(self, x, y, *args, **kwargs)

    monkeypatch.setattr(Pitch, "bin_statistic", spy)
    result = PassHeatmap().fixture(**_MATCH, fecha="2026-06-10")
    try:
        origin_x = to_statsbomb_x(30.0)
        origin_y = to_statsbomb_y(40.0)
        assert origin_x is not None and origin_y is not None
        assert captured["x"][0] == plot_x(origin_x, venue="home")
        assert captured["y"][0] == plot_y(origin_y, venue="home")
    finally:
        _close(result)


def test_away_fixture_keeps_identity_x(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, list[float]] = {}
    original = Pitch.bin_statistic

    def spy(self, x, y, *args, **kwargs):  # type: ignore[no-untyped-def]
        captured["x"] = [float(value) for value in x]
        return original(self, x, y, *args, **kwargs)

    monkeypatch.setattr(Pitch, "bin_statistic", spy)
    result = PassHeatmap().fixture(**_MATCH, fecha="2026-06-17")
    try:
        origin_x = to_statsbomb_x(22.0)
        assert origin_x is not None
        assert origin_x in captured["x"]
        assert plot_x(origin_x, venue="home") not in captured["x"]
    finally:
        _close(result)


def test_missing_fixture_raises_file_not_found() -> None:
    with pytest.raises(FileNotFoundError):
        PassHeatmap().fixture(**_MATCH, fecha="2026-01-01")


def test_invalid_fecha_raises_value_error() -> None:
    with pytest.raises(ValueError, match="fecha inválida"):
        PassHeatmap().fixture(**_MATCH, fecha="10-06-2026")
