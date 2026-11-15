"""US1 club pass network: XI, filters, umbral, colours, orientation (T009–T010)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from matplotlib.collections import PathCollection

import lpf.analytics
from lpf.analytics.data.opta.qualifiers import to_pitch_x, to_pitch_y
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.analytics.viz.pass_network import PassNetwork
from lpf.analytics.viz.shot_map import plot_x, plot_y
from lpf.analytics.viz.style import AWAY_COLOR, HOME_COLOR, UNLOCATED_LABEL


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


def _pitch_offsets(figure) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for axes in figure.axes:
        for collection in axes.collections:
            if not isinstance(collection, PathCollection):
                continue
            offsets = collection.get_offsets()
            if getattr(offsets, "size", 0) == 0:
                continue
            for x, y in offsets:
                if 0.0 <= float(x) <= 105.0 and 0.0 <= float(y) <= 68.0:
                    points.append((float(x), float(y)))
    return points


def _node_sizes(figure) -> list[float]:
    sizes: list[float] = []
    for axes in figure.axes:
        for collection in axes.collections:
            if not isinstance(collection, PathCollection):
                continue
            offsets = collection.get_offsets()
            if getattr(offsets, "size", 0) == 0:
                continue
            raw = collection.get_sizes()
            sizes.extend(float(s) for s in raw)
    return sizes


def _face_colours(figure) -> set[tuple[float, float, float]]:
    colours: set[tuple[float, float, float]] = set()
    for axes in figure.axes:
        for collection in axes.collections:
            if not isinstance(collection, PathCollection):
                continue
            offsets = collection.get_offsets()
            if getattr(offsets, "size", 0) == 0:
                continue
            for rgba in collection.get_facecolors():
                colours.add(tuple(float(c) for c in rgba[:3]))
        for line in axes.lines:
            color = line.get_color()
            if isinstance(color, str) and color.startswith("#"):
                colours.add(_hex_to_rgb(color))
    return colours


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    value = hex_color.lstrip("#")
    return tuple(int(value[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def _close_to(
    colours: set[tuple[float, float, float]],
    target: tuple[float, float, float],
    *,
    tol: float = 0.08,
) -> bool:
    return any(
        all(abs(a - b) < tol for a, b in zip(rgb, target, strict=True))
        for rgb in colours
    )


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def test_default_umbral_counts_starter_open_play_edges() -> None:
    result = _club()
    try:
        assert result["scope"] == "club-match"
        assert result["umbral"] == 1
        assert result["total_passes"] == 4
        assert result["n_edges"] == 2
        assert result["n_nodes"] == 3
        assert result["centralisation_index"] == pytest.approx(0.625)
        assert result["sin_ubicacion"] == 1
        assert result["cobertura_incompleta"] is False
        text = _figure_text(result["figure"])
        assert "pn-h01" in text
        assert "pn-h02" in text
        assert "pn-h03" in text
        assert "pn-h12" not in text
        assert UNLOCATED_LABEL in text
    finally:
        _close(result)


def test_explicit_umbral_one_matches_default() -> None:
    default = _club()
    explicit = _club(umbral=1)
    try:
        assert default["total_passes"] == explicit["total_passes"]
        assert default["n_edges"] == explicit["n_edges"]
        assert default["n_nodes"] == explicit["n_nodes"]
        assert default["sin_ubicacion"] == explicit["sin_ubicacion"]
    finally:
        _close(default)
        _close(explicit)


def test_umbral_two_drops_weight_one_edge() -> None:
    result = _club(umbral=2)
    try:
        assert result["umbral"] == 2
        assert result["n_edges"] == 1
        assert result["total_passes"] == 3
        assert result["n_nodes"] == 2
        text = _figure_text(result["figure"])
        assert "pn-h03" not in text
        assert "pn-h01" in text
        assert "pn-h02" in text
    finally:
        _close(result)


def test_sub_set_piece_failed_and_rival_are_excluded() -> None:
    result = _club()
    try:
        text = _figure_text(result["figure"])
        assert "pn-h12" not in text
        assert "pn-a01" not in text
        throw_in_x = plot_x(to_pitch_x(5.0), venue="home")
        plotted = [x for x, _y in _pitch_offsets(result["figure"])]
        assert not any(abs(x - throw_in_x) < 0.5 for x in plotted)
        assert result["total_passes"] == 4
    finally:
        _close(result)


def test_node_size_grows_with_drawn_volume() -> None:
    result = _club()
    try:
        sizes = _node_sizes(result["figure"])
        assert len(sizes) >= 3
        assert max(sizes) > min(sizes)
    finally:
        _close(result)


def test_network_uses_club_primary_not_home_away_palette() -> None:
    result = _club()
    try:
        colours = _face_colours(result["figure"])
        primary = _hex_to_rgb(team_color("home-fc", "primary"))
        home = _hex_to_rgb(HOME_COLOR)
        away = _hex_to_rgb(AWAY_COLOR)
        assert _close_to(colours, primary)
        assert not _close_to(colours, home)
        assert not _close_to(colours, away)
    finally:
        _close(result)


def test_home_node_origin_is_mirrored_left() -> None:
    result = _club()
    try:
        expected = plot_x(to_pitch_x(40.0), venue="home")
        assert expected > PITCH_LENGTH / 2
        xs = [x for x, _y in _pitch_offsets(result["figure"])]
        assert any(abs(x - expected) < 8.0 for x in xs)
    finally:
        _close(result)


def test_plot_y_mirrors_the_side_attacking_right() -> None:
    assert plot_y(20.0, venue="home") == pytest.approx(20.0)
    assert plot_y(20.0, venue="away") == pytest.approx(48.0)


def test_away_node_origin_mirrors_y() -> None:
    result = _club(equipo="away-fc", rival="home-fc")
    try:
        raw_y = to_pitch_y(40.0)
        expected_y = plot_y(raw_y, venue="away")
        assert expected_y == pytest.approx(PITCH_WIDTH - raw_y)
        ys = [y for _x, y in _pitch_offsets(result["figure"])]
        assert any(abs(y - expected_y) < 8.0 for y in ys)
    finally:
        _close(result)


def test_reciprocal_passes_share_one_edge() -> None:
    result = _club()
    try:
        # Two h01→h02, one h02→h01, one h01→h03 → two undirected edges.
        assert result["total_passes"] == 4
        assert result["n_edges"] == 2
    finally:
        _close(result)


def test_umbral_below_one_raises() -> None:
    with pytest.raises(ValueError, match="umbral"):
        _club(umbral=0)


def test_missing_starting_xi_raises(tmp_path: Path) -> None:
    configure_matches(tmp_path, "pm_complete")
    with pytest.raises(ValueError):
        _club()
