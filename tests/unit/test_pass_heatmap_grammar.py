"""US5: shared visual grammar with pass map (T030)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_rgb
from matplotlib.text import Text

import lpf.analytics
from lpf.analytics.viz.style import (
    AWAY_COLOR,
    COVERAGE_INCOMPLETE_LABEL,
    FOOTER_SIZE,
    HOME_COLOR,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    UNLOCATED_LABEL,
)


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'ph_complete')


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def _text_artists(figure) -> list[Text]:
    return [
        artist
        for artist in figure.findobj(lambda obj: isinstance(obj, Text))
        if artist.get_text()
    ]


def _fontsize_for(figure, substring: str) -> float | None:
    for artist in _text_artists(figure):
        if substring in artist.get_text():
            return float(artist.get_fontsize())
    return None


def _figure_text(figure) -> str:
    return "\n".join(artist.get_text() for artist in _text_artists(figure))


def test_shared_type_sizes_and_spanish_stamps() -> None:
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
    )
    try:
        figure = result["figure"]
        assert _fontsize_for(figure, "Home FC") == TITLE_SIZE
        assert _fontsize_for(figure, "fecha 1") == SUBTITLE_SIZE
        assert _fontsize_for(figure, "9 pases") == FOOTER_SIZE
        text = _figure_text(figure)
        assert f"1 {UNLOCATED_LABEL}" in text
        assert COVERAGE_INCOMPLETE_LABEL not in text
        assert "ataque" in text
    finally:
        _close(result)


def test_tournament_incomplete_coverage_stamp(tmp_path: Path) -> None:
    configure_matches(tmp_path, "ph_complete", "ph_visitor")
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
    )
    try:
        text = _figure_text(result["figure"])
        assert COVERAGE_INCOMPLETE_LABEL in text
        assert "partidos" in text
    finally:
        _close(result)


def test_heatmap_has_horizontal_count_colorbar() -> None:
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
    )
    try:
        text = _figure_text(result["figure"])
        assert "por celda" in text
        assert "Jugadores" not in text
        assert "Away FC" in text
    finally:
        _close(result)


def test_heatmap_player_bars_use_drawn_origins() -> None:
    general = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
        jugadores=True,
    )
    danger = lpf.analytics.plot_danger_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
        jugadores=True,
    )
    try:
        general_text = _figure_text(general["figure"])
        danger_text = _figure_text(danger["figure"])
        assert "Jugadores" in general_text
        assert "Jugadores" in danger_text
        assert "9" in general_text
        assert "2" in danger_text
    finally:
        _close(general)
        _close(danger)


def test_recepcion_drops_pass_without_destination() -> None:
    salida = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026,
        torneo="apertura",
        rival="away-fc",
        punto="salida",
    )
    recepcion = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026,
        torneo="apertura",
        rival="away-fc",
        punto="recepcion",
    )
    try:
        assert salida["total_passes"] == recepcion["total_passes"] + 1
        assert recepcion["sin_ubicacion"] >= 1
        assert "Salida" in _figure_text(salida["figure"])
        assert "Recepción" in _figure_text(recepcion["figure"])
        with pytest.raises(ValueError, match="punto"):
            lpf.analytics.plot_pass_heatmap(
                "home-fc",
                anio=2026,
                torneo="apertura",
                rival="away-fc",
                punto="medio",  # type: ignore[arg-type]
            )
    finally:
        _close(salida)
        _close(recepcion)


def test_heatmap_cells_not_home_away_fill() -> None:
    result = lpf.analytics.plot_pass_heatmap(
        "home-fc",
        anio=2026, torneo="apertura",
        rival="away-fc",
    )
    try:
        meshes = [
            coll
            for ax in result["figure"].axes
            for coll in ax.collections
            if hasattr(coll, "get_cmap")
        ]
        cmap = meshes[0].get_cmap()
        hot = to_rgb(cmap(1.0)[:3])
        assert hot != to_rgb(HOME_COLOR)
        assert hot != to_rgb(AWAY_COLOR)
    finally:
        _close(result)
