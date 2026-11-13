"""US3: shared legend order, markers and home/away palette (T028)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from matplotlib.collections import PathCollection
from matplotlib.colors import to_rgba

import lpf.analytics
from lpf.analytics.data.team_colors import player_colors, vs_rival_colors
from lpf.analytics.viz.shot_map import ShotMap
from lpf.analytics.viz.style import (
    AWAY_COLOR,
    GOAL_MARKER_SIZE,
    HOME_COLOR,
    LEGEND_CATEGORIES,
    LEGEND_LABELS_ES,
    MARKER_ZORDER,
    SHOT_MARKER_SIZE,
    SHOT_MARKERS,
)


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'sm_complete')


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


def _collection_rgbs(figure) -> list[tuple[float, float, float]]:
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


def _marker_signatures(figure) -> set[tuple]:
    signatures: set[tuple] = set()
    for axes in figure.axes:
        for collection in axes.collections:
            if not isinstance(collection, PathCollection):
                continue
            if getattr(collection.get_offsets(), "size", 0) == 0:
                continue
            for path in collection.get_paths():
                signatures.add(
                    tuple(
                        (round(float(x), 4), round(float(y), 4)) for x, y in path.vertices
                    )
                )
    return signatures


def test_style_constants_match_spanish_spec_order() -> None:
    assert LEGEND_CATEGORIES == (
        "goles",
        "al_arco",
        "palos",
        "bloqueados",
        "desviados",
    )
    assert LEGEND_LABELS_ES["goles"] == "Goles"
    assert LEGEND_LABELS_ES["al_arco"] == "Al arco"
    assert LEGEND_LABELS_ES["palos"] == "Palos"
    assert LEGEND_LABELS_ES["bloqueados"] == "Bloqueados"
    assert LEGEND_LABELS_ES["desviados"] == "Desviados"
    assert SHOT_MARKERS == {
        "goles": "*",
        "al_arco": "o",
        "palos": "^",
        "bloqueados": "s",
        "desviados": "X",
    }
    assert GOAL_MARKER_SIZE == 350.0
    assert MARKER_ZORDER["goles"] > MARKER_ZORDER["al_arco"] > MARKER_ZORDER["palos"]
    assert MARKER_ZORDER["palos"] > MARKER_ZORDER["desviados"] > MARKER_ZORDER["bloqueados"]
    assert HOME_COLOR != AWAY_COLOR


def test_vs_rival_and_player_share_legend_markers_and_palette(tmp_path: Path) -> None:
    mapper = ShotMap()
    vs_rival = lpf.analytics.plot_shot_map_vs_rival(
        anio=2026, torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
    )
    configure_matches(tmp_path, "sm_complete", "sm_partial", "sm_visitor")
    player = mapper.player(
        anio=2026, torneo="apertura",
        equipo="home-fc",
        jugador="player-home-shooter",
    )
    try:
        assert list(vs_rival["legend"]) == list(LEGEND_CATEGORIES)
        assert list(player["legend"]) == list(LEGEND_CATEGORIES)

        vs_text = _figure_text(vs_rival["figure"])
        player_text = _figure_text(player["figure"])
        for label in LEGEND_LABELS_ES.values():
            assert label in vs_text
            assert label in player_text

        vs_home, vs_away = vs_rival_colors("home-fc", "away-fc")
        vs_home_rgb = to_rgba(vs_home)[:3]
        vs_away_rgb = to_rgba(vs_away)[:3]
        player_palette = player_colors("home-fc")
        player_home_rgb = to_rgba(player_palette["home"])[:3]
        player_away_rgb = to_rgba(player_palette["away"])[:3]
        vs_rgbs = _collection_rgbs(vs_rival["figure"])
        player_rgbs = _collection_rgbs(player["figure"])
        assert any(pytest.approx(vs_home_rgb, abs=0.05) == rgb for rgb in vs_rgbs)
        assert any(pytest.approx(vs_away_rgb, abs=0.05) == rgb for rgb in vs_rgbs)
        assert any(pytest.approx(player_home_rgb, abs=0.05) == rgb for rgb in player_rgbs)
        assert any(pytest.approx(player_away_rgb, abs=0.05) == rgb for rgb in player_rgbs)

        vs_markers = _marker_signatures(vs_rival["figure"])
        player_markers = _marker_signatures(player["figure"])
        assert player_markers
        assert player_markers <= vs_markers
    finally:
        plt.close(vs_rival["figure"])
        plt.close(player["figure"])


def _footer_legend(figure):
    for axes in figure.axes:
        legend = axes.get_legend()
        if legend is not None:
            return legend
    return None


def test_legend_shows_marker_before_each_caption() -> None:
    result = lpf.analytics.plot_shot_map_vs_rival(
        anio=2026, torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
    )
    try:
        legend = _footer_legend(result["figure"])
        assert legend is not None
        handles = list(legend.legend_handles)
        labels = [text.get_text() for text in legend.get_texts()]
        expected_markers: list[str] = []
        for category in LEGEND_CATEGORIES:
            expected_markers.extend([SHOT_MARKERS[category], SHOT_MARKERS[category]])
        assert [handle.get_marker() for handle in handles] == expected_markers
        n_cats = len(LEGEND_CATEGORIES)
        assert len(labels) == n_cats * 2
        for index, category in enumerate(LEGEND_CATEGORIES):
            assert LEGEND_LABELS_ES[category] in labels[index * 2]
            assert LEGEND_LABELS_ES[category] in labels[index * 2 + 1]
        home_color, away_color = vs_rival_colors("home-fc", "away-fc")
        home_rgb = to_rgba(home_color)[:3]
        away_rgb = to_rgba(away_color)[:3]
        for handle in handles[0::2]:
            assert pytest.approx(home_rgb, abs=0.05) == to_rgba(
                handle.get_markerfacecolor()
            )[:3]
        for handle in handles[1::2]:
            assert pytest.approx(away_rgb, abs=0.05) == to_rgba(
                handle.get_markerfacecolor()
            )[:3]
    finally:
        plt.close(result["figure"])


def test_goals_are_larger_and_drawn_above_other_outcomes() -> None:
    result = lpf.analytics.plot_shot_map_vs_rival(
        anio=2026, torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
    )
    try:
        sizes_by_zorder: dict[int, float] = {}
        for axes in result["figure"].axes:
            for collection in axes.collections:
                if not isinstance(collection, PathCollection):
                    continue
                sizes = collection.get_sizes()
                if getattr(sizes, "size", 0) == 0:
                    continue
                zorder = int(collection.get_zorder())
                if zorder not in MARKER_ZORDER.values():
                    continue
                sizes_by_zorder[zorder] = float(sizes[0])
        assert sizes_by_zorder[MARKER_ZORDER["goles"]] == pytest.approx(GOAL_MARKER_SIZE)
        for category in ("al_arco", "palos", "bloqueados", "desviados"):
            assert sizes_by_zorder[MARKER_ZORDER[category]] == pytest.approx(
                SHOT_MARKER_SIZE
            )
    finally:
        plt.close(result["figure"])


def test_vs_rival_figure_uses_club_palette_on_collision(monkeypatch: pytest.MonkeyPatch) -> None:
    from lpf.analytics.data import team_colors as colors_mod

    monkeypatch.setitem(
        colors_mod.TEAM_COLORS,
        "home-fc",
        {"primary": "#01438c", "secondary": "#ffffff"},
    )
    monkeypatch.setitem(
        colors_mod.TEAM_COLORS,
        "away-fc",
        {"primary": "#01438c", "secondary": "#f8bd01"},
    )
    result = lpf.analytics.plot_shot_map_vs_rival(
        anio=2026, torneo="apertura",
        equipo="home-fc",
        rival="away-fc",
    )
    try:
        rgbs = _collection_rgbs(result["figure"])
        home_rgb = to_rgba("#01438c")[:3]
        away_rgb = to_rgba("#f8bd01")[:3]
        assert any(pytest.approx(home_rgb, abs=0.05) == rgb for rgb in rgbs)
        assert any(pytest.approx(away_rgb, abs=0.05) == rgb for rgb in rgbs)
    finally:
        plt.close(result["figure"])
