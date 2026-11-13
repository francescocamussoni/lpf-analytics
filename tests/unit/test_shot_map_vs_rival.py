"""US1 vs-rival shot map: orientation, legend, official score, coverage (T015)."""

from __future__ import annotations

from event_layout import configure_matches

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest
from matplotlib.collections import PathCollection

import lpf.analytics
from lpf.analytics.data.opta.qualifiers import to_pitch_x
from lpf.analytics.models.pitch import PITCH_LENGTH
from lpf.analytics.viz.shot_map import (
    ShotMap,
    format_legend_count,
    format_official_score,
    plot_x,
)
from lpf.analytics.viz.style import (
    COVERAGE_INCOMPLETE_LABEL,
    LEGEND_CATEGORIES,
    SCORE_UNAVAILABLE,
    UNLOCATED_LABEL,
)

_EN_DASH = "\u2013"


@pytest.fixture(autouse=True)
def _configure_year_layout(tmp_path: Path) -> None:
    configure_matches(tmp_path, 'sm_complete')


def _vs_rival(**kwargs: str) -> dict:
    params = {
        "anio": 2026, "torneo": "apertura",
        "equipo": "home-fc",
        "rival": "away-fc",
    }
    params.update(kwargs)
    return lpf.analytics.plot_shot_map_vs_rival(**params)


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


def _shot_xs(figure) -> list[float]:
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


def _close(result: dict) -> None:
    figure = result.get("figure")
    if figure is not None:
        plt.close(figure)


def test_vs_rival_scope_and_official_score_differ_from_drawn_goals() -> None:
    result = _vs_rival()
    try:
        assert result["scope"] == "match-vs-rival"
        assert result["scores"]["score_home"] == 2
        assert result["scores"]["score_away"] == 1
        legend = result["legend"]
        assert legend["goles"] == (1, 0)
        assert legend["goles"] != (
            result["scores"]["score_home"],
            result["scores"]["score_away"],
        )
        header = format_official_score(2, 1)
        assert header == f"2{_EN_DASH}1"
        assert header in _figure_text(result["figure"])
        assert format_legend_count("goles", 1) in _figure_text(result["figure"])
        assert format_legend_count("goles", 0) in _figure_text(result["figure"])
    finally:
        _close(result)


def test_vs_rival_legend_counts_only_located_shots() -> None:
    result = _vs_rival()
    try:
        legend = result["legend"]
        for category in LEGEND_CATEGORIES:
            assert category in legend
        assert legend["goles"] == (1, 0)
        assert legend["al_arco"] == (1, 0)
        assert legend["palos"] == (0, 1)
        assert legend["bloqueados"] == (0, 1)
        assert legend["desviados"] == (0, 1)
        assert result["total_shots_home"] == 2
        assert result["total_shots_away"] == 3
        assert result["sin_ubicacion"] == 1
        text = _figure_text(result["figure"])
        assert UNLOCATED_LABEL in text
        assert "1" in text
        assert result["cobertura_incompleta"] is False
        assert COVERAGE_INCOMPLETE_LABEL not in text
    finally:
        _close(result)


def test_vs_rival_home_attacks_left_away_attacks_right() -> None:
    result = _vs_rival()
    try:
        plotted = _shot_xs(result["figure"])
        home_xs = {
            plot_x(to_pitch_x(88.0), venue="home"),
            plot_x(to_pitch_x(85.0), venue="home"),
        }
        away_xs = {
            plot_x(to_pitch_x(90.0), venue="away"),
            plot_x(to_pitch_x(82.0), venue="away"),
            plot_x(to_pitch_x(78.0), venue="away"),
        }
        unlocated = plot_x(to_pitch_x(0.0), venue="home")
        for expected in home_xs | away_xs:
            assert any(abs(x - expected) < 0.2 for x in plotted), expected
        assert all(x < PITCH_LENGTH / 2 for x in home_xs)
        assert all(x > PITCH_LENGTH / 2 for x in away_xs)
        assert not any(abs(x - unlocated) < 0.2 for x in plotted)
    finally:
        _close(result)


def test_vs_rival_missing_score_shows_sd_and_incomplete_stamp(tmp_path: Path) -> None:
    configure_matches(tmp_path, "sm_partial")
    result = _vs_rival()
    try:
        assert result["scores"]["score_home"] is None
        assert result["scores"]["score_away"] is None
        text = _figure_text(result["figure"])
        assert SCORE_UNAVAILABLE in text
        assert result["cobertura_incompleta"] is True
        assert COVERAGE_INCOMPLETE_LABEL in text
        assert result["sin_ubicacion"] == 1
        assert result["legend"]["al_arco"] == (1, 0)
        assert result["total_shots_home"] == 1
        assert result["total_shots_away"] == 0
    finally:
        _close(result)


def test_vs_rival_missing_match_raises() -> None:
    with pytest.raises(FileNotFoundError):
        _vs_rival(fecha="1999-01-01")


def test_vs_rival_invalid_date_raises() -> None:
    with pytest.raises(FileNotFoundError):
        _vs_rival(fecha="10-04-2026")
