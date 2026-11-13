"""US2: shared type sizes, pitch orientation, ES stamps, outcome palette (T016)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from matplotlib.collections import PathCollection
from matplotlib.text import Text

import lpf.analytics
from lpf.analytics.data.opta.qualifiers import to_pitch_x
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.viz.pass_map import PassMap
from lpf.analytics.viz.shot_map import ShotMap, plot_x
from lpf.analytics.viz.style import (
    COVERAGE_INCOMPLETE_LABEL,
    FONT_FAMILY,
    FOOTER_SIZE,
    SIDELINE_SIZE,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    UNLOCATED_LABEL,
)


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'pm_complete')


def _pass_player(**kwargs: str) -> dict:
    params = {
        "anio": 2026, "torneo": "apertura",
        "equipo": "home-fc",
        "rival": "away-fc",
        "jugador": "player-pass-map-001",
    }
    params.update(kwargs)
    return lpf.analytics.plot_pass_map_player(**params)


def _shot_player() -> dict:
    return ShotMap().player(
        anio=2026, torneo="apertura",
        equipo="home-fc",
        jugador="player-home-shooter",
    )


def _figure_text(figure) -> str:
    chunks: list[str] = []
    for artist in figure.findobj(lambda obj: hasattr(obj, "get_text")):
        try:
            text = artist.get_text()
        except TypeError:
            continue
        if text:
            chunks.append(str(text))
    return "\n".join(chunks)


def _text_artists(figure) -> list[Text]:
    artists: list[Text] = []
    for artist in figure.findobj(lambda obj: isinstance(obj, Text)):
        if artist.get_text():
            artists.append(artist)
    return artists


def _fontsize_for(figure, substring: str) -> float | None:
    for artist in _text_artists(figure):
        if substring in artist.get_text():
            return float(artist.get_fontsize())
    return None


def _pitch_xs(figure) -> list[float]:
    xs: list[float] = []
    for axes in figure.axes:
        for collection in axes.collections:
            if not isinstance(collection, PathCollection):
                continue
            offsets = collection.get_offsets()
            if getattr(offsets, "size", 0) == 0:
                continue
            for x, y in offsets:
                if 0.0 <= float(x) <= 105.0 and 0.0 <= float(y) <= 68.0:
                    xs.append(float(x))
    return xs


def test_pass_map_uses_club_palette_on_the_figure() -> None:
    result = _pass_player()
    try:
        completed = team_color("home-fc", "primary")
        failed = team_color("home-fc", "secondary")
        rgbs: list[tuple[float, float, float]] = []
        for axes in result["figure"].axes:
            for collection in axes.collections:
                if not isinstance(collection, PathCollection):
                    continue
                for color in collection.get_facecolors():
                    rgbs.append(tuple(float(channel) for channel in color[:3]))
        from matplotlib.colors import to_rgba

        assert any(pytest.approx(to_rgba(completed)[:3], abs=0.08) == rgb for rgb in rgbs)
        assert any(pytest.approx(to_rgba(failed)[:3], abs=0.08) == rgb for rgb in rgbs)
    finally:
        plt.close(result["figure"])


def test_pass_map_reuses_shot_map_type_tokens_on_the_figure() -> None:
    result = _pass_player()
    try:
        sizes = {round(float(artist.get_fontsize()), 1) for artist in _text_artists(result["figure"])}
        assert TITLE_SIZE in sizes
        assert SUBTITLE_SIZE in sizes
        assert FOOTER_SIZE in sizes
        assert SIDELINE_SIZE in sizes

        assert _fontsize_for(result["figure"], result["jugador_name"]) == pytest.approx(
            TITLE_SIZE
        )
        assert _fontsize_for(result["figure"], "pases") == pytest.approx(FOOTER_SIZE)
        assert _fontsize_for(result["figure"], UNLOCATED_LABEL) == pytest.approx(
            FOOTER_SIZE
        )
        families: list[str] = []
        for artist in _text_artists(result["figure"]):
            family = artist.get_fontfamily()
            if isinstance(family, str):
                families.append(family)
            else:
                families.extend(str(item) for item in family)
        assert FONT_FAMILY in families
    finally:
        plt.close(result["figure"])


def test_pass_map_and_shot_map_player_share_figure_size_and_title_scale(tmp_path: Path) -> None:
    passes = _pass_player()
    configure_matches(tmp_path, "sm_complete")
    shots = _shot_player()
    try:
        assert tuple(passes["figure"].get_size_inches()) == tuple(
            shots["figure"].get_size_inches()
        )
        pass_title = _fontsize_for(passes["figure"], passes["jugador_name"])
        shot_title = _fontsize_for(shots["figure"], shots["jugador_name"])
        assert pass_title == pytest.approx(TITLE_SIZE)
        assert shot_title == pytest.approx(TITLE_SIZE)
        assert pass_title == pytest.approx(shot_title)
    finally:
        plt.close(passes["figure"])
        plt.close(shots["figure"])


def test_pass_map_home_orientation_uses_shot_map_plot_x() -> None:
    result = _pass_player()
    try:
        plotted = _pitch_xs(result["figure"])
        expected = plot_x(to_pitch_x(40.0), venue="home")
        unmirrored = to_pitch_x(40.0)
        assert expected != pytest.approx(unmirrored)
        assert any(abs(x - expected) < 0.5 for x in plotted)
        assert not any(abs(x - unmirrored) < 0.5 for x in plotted)
    finally:
        plt.close(result["figure"])


def test_pass_map_stamps_use_the_same_spanish_labels_as_shot_maps(tmp_path: Path) -> None:
    configure_matches(tmp_path, "pm_complete")
    complete = _pass_player()
    configure_matches(tmp_path, "pm_partial")
    partial = _pass_player()
    try:
        complete_text = _figure_text(complete["figure"])
        partial_text = _figure_text(partial["figure"])
        assert UNLOCATED_LABEL in complete_text
        unlocated = f"{complete['sin_ubicacion']} {UNLOCATED_LABEL}"
        assert unlocated in complete_text
        assert COVERAGE_INCOMPLETE_LABEL not in complete_text
        assert COVERAGE_INCOMPLETE_LABEL in partial_text
        assert _fontsize_for(partial["figure"], COVERAGE_INCOMPLETE_LABEL) == pytest.approx(
            FOOTER_SIZE
        )
    finally:
        plt.close(complete["figure"])
        plt.close(partial["figure"])
