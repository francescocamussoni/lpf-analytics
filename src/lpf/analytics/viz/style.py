"""Shared visual grammar for shot maps (home/away palette, ES legend)."""

from __future__ import annotations

from typing import Final

# Home attacks left; away attacks right. Stable across vs-rival and player maps.
HOME_COLOR: Final[str] = "#1f77b4"
AWAY_COLOR: Final[str] = "#d62728"

FONT_FAMILY: Final[str] = "sans-serif"
TITLE_SIZE: Final[int] = 24
SUBTITLE_SIZE: Final[int] = 11
SIDELINE_SIZE: Final[int] = 30
LEGEND_SIZE: Final[int] = 12
FOOTER_SIZE: Final[int] = 14

# Display order in the footer legend (left to right).
LEGEND_CATEGORIES: Final[tuple[str, ...]] = (
    "goles",
    "al_arco",
    "palos",
    "bloqueados",
    "desviados",
)

LEGEND_LABELS_ES: Final[dict[str, str]] = {
    "goles": "Goles",
    "al_arco": "Al arco",
    "palos": "Palos",
    "bloqueados": "Bloqueados",
    "desviados": "Desviados",
}

SHOT_MARKERS: Final[dict[str, str]] = {
    "goles": "*",
    "al_arco": "o",
    "palos": "^",
    "bloqueados": "s",
    "desviados": "X",
}

SHOT_MARKER_SIZE: Final[float] = 140.0
GOAL_MARKER_SIZE: Final[float] = 350.0

# Higher draws on top. Goals sit above on-target, posts, deflections, blocks.
MARKER_ZORDER: Final[dict[str, int]] = {
    "goles": 9,
    "al_arco": 8,
    "palos": 7,
    "desviados": 6,
    "bloqueados": 5,
}

COVERAGE_INCOMPLETE_LABEL: Final[str] = "cobertura incompleta"
UNLOCATED_LABEL: Final[str] = "sin ubicación"
SCORE_UNAVAILABLE: Final[str] = "s/d"
TIROS_WORD: Final[str] = "tiros"
LEAGUE_NAME: Final[str] = "Liga Profesional"
EN_DASH: Final[str] = "\u2013"
CREST_HOLE_EDGE: Final[str] = "#888888"


def venue_color(venue: str) -> str:
    """Return the home or away colour for ``venue`` in ``{\"home\", \"away\"}``."""
    if venue == "away":
        return AWAY_COLOR
    return HOME_COLOR


def legend_label(category: str) -> str:
    """Spanish legend caption for a category key."""
    return LEGEND_LABELS_ES.get(category, category)


def format_legend_pair(category: str, home: int, away: int) -> str:
    """``Goles (2–1)`` — home count first, away second."""
    return f"{legend_label(category)} ({home}{EN_DASH}{away})"


def format_legend_count(category: str, count: int) -> str:
    """``Goles (3)`` for the player-tournament map."""
    return f"{legend_label(category)} ({count})"


def format_official_score(score_home: int | None, score_away: int | None) -> str:
    """Official header: ``2–1`` or ``s/d`` if either side is missing."""
    if score_home is None or score_away is None:
        return SCORE_UNAVAILABLE
    return f"{score_home}{EN_DASH}{score_away}"


def format_unlocated(count: int) -> str:
    """``2 sin ubicación``."""
    return f"{count} {UNLOCATED_LABEL}"


def format_shots_pair(home: int, away: int) -> str:
    """``3–4 tiros`` under the vs-rival pitch."""
    return f"{home}{EN_DASH}{away} {TIROS_WORD}"


def format_shots_total(count: int) -> str:
    """``7 tiros`` under the player pitch."""
    return f"{count} {TIROS_WORD}"


def legend_line_pairs(legend: dict[str, tuple[int, int]]) -> str:
    """All vs-rival legend items in display order."""
    return "   ".join(
        format_legend_pair(category, *legend[category]) for category in LEGEND_CATEGORIES
    )


def legend_line_counts(legend: dict[str, int]) -> str:
    """All player-map legend items in display order."""
    return "   ".join(
        format_legend_count(category, legend[category]) for category in LEGEND_CATEGORIES
    )
