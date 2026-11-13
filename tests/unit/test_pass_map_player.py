"""US1 player pass map: orientation, legend, colours, filters (T009)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from matplotlib.collections import PathCollection
from matplotlib.patches import FancyArrow, FancyArrowPatch

import lpf.analytics
from lpf.analytics.data.opta.qualifiers import to_pitch_x
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.models.pitch import PITCH_LENGTH
from lpf.analytics.viz.pass_map import PassMap
from lpf.analytics.viz.shot_map import plot_x
from lpf.analytics.viz.style import (
    ATTACK_LABEL,
    COVERAGE_INCOMPLETE_LABEL,
    UNLOCATED_LABEL,
    format_pass_legend_count,
)


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'pm_complete')


def _player(**kwargs: str) -> dict:
    params = {
        "anio": 2026, "torneo": "apertura",
        "equipo": "home-fc",
        "rival": "away-fc",
        "jugador": "player-pass-map-001",
    }
    params.update(kwargs)
    return lpf.analytics.plot_pass_map_player(**params)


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
        for patch in axes.patches:
            if isinstance(patch, (FancyArrow, FancyArrowPatch)):
                xs.append(float(patch.get_x()))
    return xs


def _face_colours(figure) -> set[tuple[float, float, float]]:
    colours: set[tuple[float, float, float]] = set()
    for axes in figure.axes:
        for collection in axes.collections:
            if not isinstance(collection, PathCollection):
                continue
            offsets = collection.get_offsets()
            if getattr(offsets, "size", 0) == 0:
                continue
            facecolors = getattr(collection, "get_facecolors", lambda: [])()
            for rgba in facecolors:
                colours.add(tuple(float(c) for c in rgba[:3]))
        for patch in axes.patches:
            if not isinstance(patch, (FancyArrow, FancyArrowPatch)):
                continue
            face = patch.get_facecolor()
            if face is not None and len(face) >= 3:
                colours.add(tuple(float(c) for c in face[:3]))
    return colours


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    value = hex_color.lstrip("#")
    return tuple(int(value[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def test_player_scope_legend_and_unlocated() -> None:
    result = _player()
    try:
        assert result["scope"] == "player-match"
        assert result["jugador_id"] == "player-pass-map-001"
        assert result["legend"]["completados"] == 1
        assert result["legend"]["fallidos"] == 1
        assert result["total_passes"] == 2
        assert result["sin_ubicacion"] == 2
        assert result["cobertura_incompleta"] is False
        text = _figure_text(result["figure"])
        assert format_pass_legend_count("completados", 1) in text
        assert format_pass_legend_count("fallidos", 1) in text
        assert UNLOCATED_LABEL in text
        assert ATTACK_LABEL in text
        assert COVERAGE_INCOMPLETE_LABEL not in text
    finally:
        _close(result)


def test_player_excludes_set_pieces_and_rival_passes() -> None:
    result = _player()
    try:
        assert result["total_passes"] == 2
        assert result["legend"]["completados"] + result["legend"]["fallidos"] == 2
    finally:
        _close(result)


def test_player_home_attacks_left() -> None:
    result = _player()
    try:
        plotted = _pitch_xs(result["figure"])
        expected_start = plot_x(to_pitch_x(40.0), venue="home")
        expected_fail = plot_x(to_pitch_x(55.0), venue="home")
        throw_in = plot_x(to_pitch_x(5.0), venue="home")
        assert expected_start > PITCH_LENGTH / 2
        assert any(abs(x - expected_start) < 0.5 for x in plotted)
        assert any(abs(x - expected_fail) < 0.5 for x in plotted)
        assert not any(abs(x - throw_in) < 0.5 for x in plotted)
    finally:
        _close(result)


def test_player_uses_club_primary_and_secondary() -> None:
    result = _player()
    try:
        colours = _face_colours(result["figure"])
        completed = _hex_to_rgb(team_color("home-fc", "primary"))
        failed = _hex_to_rgb(team_color("home-fc", "secondary"))

        def close_to(target: tuple[float, float, float]) -> bool:
            return any(
                all(abs(a - b) < 0.08 for a, b in zip(rgb, target, strict=True))
                for rgb in colours
            )

        assert close_to(completed)
        assert close_to(failed)
        found_alpha = False
        for axes in result["figure"].axes:
            for collection in axes.collections:
                if not isinstance(collection, PathCollection):
                    continue
                offsets = collection.get_offsets()
                if getattr(offsets, "size", 0) == 0:
                    continue
                alpha = collection.get_alpha()
                if alpha is not None and abs(float(alpha) - 0.5) < 0.05:
                    found_alpha = True
                for rgba in collection.get_facecolors():
                    if len(rgba) >= 4 and abs(float(rgba[3]) - 0.5) < 0.08:
                        found_alpha = True
        assert found_alpha
    finally:
        _close(result)


def test_player_unknown_jugador_raises() -> None:
    with pytest.raises(ValueError):
        _player(jugador="nobody-here")


def test_player_missing_match_raises() -> None:
    with pytest.raises(FileNotFoundError):
        _player(fecha="1999-01-01")


def test_player_invalid_date_raises() -> None:
    with pytest.raises(FileNotFoundError):
        _player(fecha="10-06-2026")


def test_player_partial_match_stamps_incomplete_coverage(tmp_path: Path) -> None:
    configure_matches(tmp_path, "pm_partial")
    result = _player()
    try:
        assert result["cobertura_incompleta"] is True
        assert COVERAGE_INCOMPLETE_LABEL in _figure_text(result["figure"])
        assert result["total_passes"] == 1
        assert result["legend"]["completados"] == 1
        assert result["legend"]["fallidos"] == 0
    finally:
        _close(result)


def test_player_crest_slot_matches_shot_map_player() -> None:
    from matplotlib.colors import to_rgba
    from matplotlib.patches import Rectangle

    result = _player()
    try:
        expected = to_rgba("#888888")[:3]
        holes = 0
        for axes in result["figure"].axes:
            for patch in axes.patches:
                if not isinstance(patch, Rectangle):
                    continue
                edge = patch.get_edgecolor()
                if edge is None or len(edge) < 3:
                    continue
                rgb = tuple(float(channel) for channel in edge[:3])
                if all(
                    abs(left - right) < 0.05
                    for left, right in zip(rgb, expected, strict=True)
                ):
                    holes += 1
        assert holes >= 1
    finally:
        _close(result)
