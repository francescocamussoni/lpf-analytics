"""US2 player-tournament shot map (T022)."""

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
from lpf.analytics.data.loader import DataLoader
from lpf.analytics.data.opta.qualifiers import to_pitch_x
from lpf.analytics.data.team_colors import player_colors
from lpf.analytics.models.pitch import PITCH_LENGTH
from lpf.analytics.viz.shot_map import ShotMap, format_legend_count, format_legend_pair, plot_x
from lpf.analytics.viz.style import (
    COVERAGE_INCOMPLETE_LABEL,
    LEGEND_CATEGORIES,
    LEGEND_LABELS_ES,
    SHOT_MARKERS,
)

_EN_DASH = "\u2013"
_PLAYER = "player-home-shooter"


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'sm_complete', 'sm_partial', 'sm_visitor')


def _player(*, jugador: str = _PLAYER) -> dict:
    return ShotMap().player(
        anio=2026, torneo="apertura",
        equipo="home-fc",
        jugador=jugador,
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


def _shot_collections(figure) -> list[PathCollection]:
    found: list[PathCollection] = []
    for axes in figure.axes:
        for collection in axes.collections:
            if not isinstance(collection, PathCollection):
                continue
            offsets = collection.get_offsets()
            if getattr(offsets, "size", 0) == 0:
                continue
            found.append(collection)
    return found


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def _footer_legend(figure):
    for axes in figure.axes:
        legend = axes.get_legend()
        if legend is not None:
            return legend
    return None


def test_player_filters_shots_and_uses_integer_legend() -> None:
    result = _player()
    try:
        assert result["scope"] == "player-tournament"
        assert result["jugador_id"] == _PLAYER
        legend = result["legend"]
        for category in LEGEND_CATEGORIES:
            assert category in legend
            assert isinstance(legend[category], int)
            assert not isinstance(legend[category], bool)
        assert legend["goles"] == 1
        assert legend["al_arco"] == 2
        assert legend["palos"] == 0
        assert legend["bloqueados"] == 0
        assert legend["desviados"] == 1
        assert result["total_shots"] == 4
        assert result["sin_ubicacion"] == 1
        text = _figure_text(result["figure"])
        assert format_legend_count("goles", 1) in text
        assert format_legend_count("goles", 0) in text
        assert format_legend_pair("goles", 1, 0) not in text
        assert _EN_DASH not in format_legend_count("goles", 1)
        assert result["cobertura_incompleta"] is True
        assert COVERAGE_INCOMPLETE_LABEL in text
        assert _PLAYER in text or (result.get("jugador_name") or "") in text
    finally:
        _close(result)


def test_player_legend_splits_home_and_away_colors() -> None:
    result = _player()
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
        palette = player_colors("home-fc")
        home_rgb = to_rgba(palette["home"])[:3]
        away_rgb = to_rgba(palette["away"])[:3]
        for handle in handles[0::2]:
            assert pytest.approx(home_rgb, abs=0.05) == to_rgba(
                handle.get_markerfacecolor()
            )[:3]
        for handle in handles[1::2]:
            assert pytest.approx(away_rgb, abs=0.05) == to_rgba(
                handle.get_markerfacecolor()
            )[:3]
    finally:
        _close(result)


def test_player_home_and_away_colors_and_orientation() -> None:
    result = _player()
    try:
        home_x = plot_x(to_pitch_x(88.0), venue="home")
        away_x = plot_x(to_pitch_x(80.0), venue="away")
        palette = player_colors("home-fc")
        home_rgba = to_rgba(palette["home"])
        away_rgba = to_rgba(palette["away"])
        saw_home = False
        saw_away = False
        for collection in _shot_collections(result["figure"]):
            offsets = collection.get_offsets()
            colors = collection.get_facecolors()
            if len(colors) == 1 and len(offsets) > 1:
                colors = [colors[0]] * len(offsets)
            for (x, _y), color in zip(offsets, colors, strict=False):
                rgb = tuple(float(channel) for channel in color[:3])
                if abs(float(x) - home_x) < 0.2:
                    assert rgb == pytest.approx(home_rgba[:3], abs=0.05)
                    assert float(x) < PITCH_LENGTH / 2
                    saw_home = True
                if abs(float(x) - away_x) < 0.2:
                    assert rgb == pytest.approx(away_rgba[:3], abs=0.05)
                    assert float(x) > PITCH_LENGTH / 2
                    saw_away = True
        assert saw_home
        assert saw_away
    finally:
        _close(result)


def test_player_figure_uses_club_primary_and_secondary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lpf.analytics.data import team_colors as colors_mod

    monkeypatch.setitem(
        colors_mod.TEAM_COLORS,
        "home-fc",
        {"primary": "#01438c", "secondary": "#f8bd01"},
    )
    result = _player()
    try:
        home_x = plot_x(to_pitch_x(88.0), venue="home")
        away_x = plot_x(to_pitch_x(80.0), venue="away")
        saw_home = False
        saw_away = False
        for collection in _shot_collections(result["figure"]):
            offsets = collection.get_offsets()
            colors = collection.get_facecolors()
            if len(colors) == 1 and len(offsets) > 1:
                colors = [colors[0]] * len(offsets)
            for (x, _y), color in zip(offsets, colors, strict=False):
                rgb = tuple(float(channel) for channel in color[:3])
                if abs(float(x) - home_x) < 0.2:
                    assert rgb == pytest.approx(to_rgba("#01438c")[:3], abs=0.05)
                    saw_home = True
                if abs(float(x) - away_x) < 0.2:
                    assert rgb == pytest.approx(to_rgba("#f8bd01")[:3], abs=0.05)
                    saw_away = True
        assert saw_home
        assert saw_away
    finally:
        _close(result)


def test_player_unknown_jugador_raises() -> None:
    with pytest.raises(ValueError, match="Jugador"):
        _player(jugador="nobody-on-this-team")


def test_player_reads_only_that_club_and_tournament(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_read = Path.read_text
    events_reads: list[Path] = []

    def spy_read(self: Path, *args: object, **kwargs: object) -> str:
        text = original_read(self, *args, **kwargs)
        if self.name.endswith(".events.json"):
            events_reads.append(self.resolve())
        return text

    find_calls: list[dict[str, str | None]] = []
    original_find = DataLoader.find_matches

    def spy_find(
        self: DataLoader,
        anio: str | None = None,
        torneo: str | None = None,
        team: str | None = None,
        rival: str | None = None,
        jornada: str | None = None,
    ) -> list:
        find_calls.append(
            {
                "anio": anio,
                "torneo": torneo,
                "team": team,
                "rival": rival,
                "jornada": jornada,
            }
        )
        return original_find(
            self,
            anio=anio,
            torneo=torneo,
            team=team,
            rival=rival,
            jornada=jornada,
        )

    monkeypatch.setattr(Path, "read_text", spy_read)
    monkeypatch.setattr(DataLoader, "find_matches", spy_find)

    result = _player()
    try:
        unique = {path for path in events_reads}
        assert unique
        for path in unique:
            assert "2026" in path.parts
            assert "apertura" in path.parts
            assert "home-fc" in path.parts
            assert "test-torneo" not in path.parts
            assert "coverage-mix-torneo" not in path.parts
            assert "alpha-fc" not in path.parts
        assert {path.name for path in unique} <= {
            "sm_complete.events.json",
            "sm_partial.events.json",
            "sm_visitor.events.json",
        }
        assert find_calls
        scoped = find_calls[0]
        assert scoped["anio"] == "2026"
        assert scoped["torneo"] == "apertura"
        assert scoped["team"] == "home-fc"
        assert scoped["rival"] is None
        assert scoped["jornada"] is None
    finally:
        _close(result)
