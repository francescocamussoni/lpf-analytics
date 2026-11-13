"""US2: shared type sizes, pitch orientation, ES stamps, club palette (T017)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from matplotlib.collections import PathCollection
from matplotlib.colors import to_rgba
from matplotlib.text import Text

import lpf.analytics
from lpf.analytics.data.opta.qualifiers import to_pitch_x
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.models.pitch import PITCH_LENGTH
from lpf.analytics.naming import display_name_from_slug
from lpf.analytics.viz.pass_map import PassMap
from lpf.analytics.viz.pass_network import PassNetwork
from lpf.analytics.viz.shot_map import plot_x
from lpf.analytics.viz.style import (
    ATTACK_LABEL,
    AWAY_COLOR,
    CENTRALISATION_WORD,
    COVERAGE_INCOMPLETE_LABEL,
    FONT_FAMILY,
    FOOTER_SIZE,
    HOME_COLOR,
    LEGEND_SIZE,
    SIDELINE_SIZE,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    UNLOCATED_LABEL,
)

_TYPE_TOKENS = frozenset(
    {
        float(TITLE_SIZE),
        float(SUBTITLE_SIZE),
        float(FOOTER_SIZE),
        float(SIDELINE_SIZE),
        float(LEGEND_SIZE),
    }
)


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'pn_complete')


def _club(**kwargs: object) -> dict:
    params: dict[str, object] = {
        "anio": 2026, "torneo": "apertura",
        "equipo": "home-fc",
        "rival": "away-fc",
    }
    params.update(kwargs)
    return lpf.analytics.plot_pass_network(**params)  # type: ignore[arg-type]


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


def _node_rgbs(figure) -> list[tuple[float, float, float]]:
    rgbs: list[tuple[float, float, float]] = []
    for axes in figure.axes:
        for collection in axes.collections:
            if not isinstance(collection, PathCollection):
                continue
            if getattr(collection.get_offsets(), "size", 0) == 0:
                continue
            for color in collection.get_facecolors():
                rgbs.append(tuple(float(channel) for channel in color[:3]))
    return rgbs


def test_pass_network_reuses_shot_map_type_tokens() -> None:
    result = _club()
    try:
        sizes = {
            round(float(artist.get_fontsize()), 1) for artist in _text_artists(result["figure"])
        }
        assert TITLE_SIZE in sizes
        assert SUBTITLE_SIZE in sizes
        assert FOOTER_SIZE in sizes
        assert SIDELINE_SIZE in sizes
        assert sizes <= _TYPE_TOKENS

        club_name = display_name_from_slug("home-fc")
        assert _fontsize_for(result["figure"], club_name) == pytest.approx(TITLE_SIZE)
        assert _fontsize_for(result["figure"], "pases") == pytest.approx(FOOTER_SIZE)
        assert _fontsize_for(result["figure"], CENTRALISATION_WORD) == pytest.approx(
            FOOTER_SIZE
        )
        assert CENTRALISATION_WORD in _figure_text(result["figure"])
        assert _fontsize_for(result["figure"], UNLOCATED_LABEL) == pytest.approx(
            FOOTER_SIZE
        )
        assert _fontsize_for(result["figure"], ATTACK_LABEL) == pytest.approx(
            SUBTITLE_SIZE
        )
        assert _fontsize_for(result["figure"], "pn-h01") == pytest.approx(LEGEND_SIZE)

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


def test_pass_network_and_pass_map_share_figure_size_and_title_scale(tmp_path: Path) -> None:
    network = _club()
    configure_matches(tmp_path, "pm_complete")
    passes = lpf.analytics.plot_pass_map_player(
        anio=2026, torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
        jugador="player-pass-map-001",
    )
    try:
        assert tuple(network["figure"].get_size_inches()) == tuple(
            passes["figure"].get_size_inches()
        )
        network_title = _fontsize_for(
            network["figure"], display_name_from_slug("home-fc")
        )
        pass_title = _fontsize_for(passes["figure"], passes["jugador_name"])
        assert network_title == pytest.approx(TITLE_SIZE)
        assert pass_title == pytest.approx(TITLE_SIZE)
        assert network_title == pytest.approx(pass_title)
    finally:
        plt.close(network["figure"])
        plt.close(passes["figure"])


def test_pass_network_home_orientation_uses_shot_map_plot_x() -> None:
    result = _club()
    try:
        plotted = _pitch_xs(result["figure"])
        expected = plot_x(to_pitch_x(40.0), venue="home")
        unmirrored = to_pitch_x(40.0)
        assert expected != pytest.approx(unmirrored)
        assert expected > PITCH_LENGTH / 2
        assert any(abs(x - expected) < 8.0 for x in plotted)
        text = _figure_text(result["figure"])
        assert ATTACK_LABEL in text
    finally:
        plt.close(result["figure"])


def test_pass_network_away_orientation_is_not_mirrored() -> None:
    result = _club(equipo="away-fc", rival="home-fc")
    try:
        plotted = _pitch_xs(result["figure"])
        expected = plot_x(to_pitch_x(30.0), venue="away")
        mirrored_as_home = plot_x(to_pitch_x(30.0), venue="home")
        assert expected == pytest.approx(to_pitch_x(30.0))
        assert any(abs(x - expected) < 8.0 for x in plotted)
        assert not any(abs(x - mirrored_as_home) < 0.5 for x in plotted)
    finally:
        plt.close(result["figure"])


def test_pass_network_stamps_use_the_same_spanish_labels_as_pass_maps(tmp_path: Path) -> None:
    complete = _club()
    configure_matches(tmp_path, "pn_partial")
    partial = _club()
    try:
        complete_text = _figure_text(complete["figure"])
        partial_text = _figure_text(partial["figure"])
        assert UNLOCATED_LABEL in complete_text
        assert f"{complete['sin_ubicacion']} {UNLOCATED_LABEL}" in complete_text
        assert COVERAGE_INCOMPLETE_LABEL not in complete_text
        assert complete["cobertura_incompleta"] is False
        assert COVERAGE_INCOMPLETE_LABEL in partial_text
        assert partial["cobertura_incompleta"] is True
        assert _fontsize_for(
            partial["figure"], COVERAGE_INCOMPLETE_LABEL
        ) == pytest.approx(FOOTER_SIZE)
    finally:
        plt.close(complete["figure"])
        plt.close(partial["figure"])


def test_pass_network_nodes_use_club_primary_not_home_away() -> None:
    result = _club()
    try:
        rgbs = _node_rgbs(result["figure"])
        primary = to_rgba(team_color("home-fc", "primary"))[:3]
        home = to_rgba(HOME_COLOR)[:3]
        away = to_rgba(AWAY_COLOR)[:3]
        assert any(pytest.approx(primary, abs=0.08) == rgb for rgb in rgbs)
        assert not any(pytest.approx(home, abs=0.08) == rgb for rgb in rgbs)
        assert not any(pytest.approx(away, abs=0.08) == rgb for rgb in rgbs)
    finally:
        plt.close(result["figure"])
