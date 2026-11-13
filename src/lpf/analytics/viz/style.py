"""Shared visual grammar: shot maps, pass maps, and passing-network scale."""

from __future__ import annotations

from typing import Final

# Home attacks left; away attacks right. Stable across vs-rival and player maps.
HOME_COLOR: Final[str] = "#1f77b4"
AWAY_COLOR: Final[str] = "#d62728"

# Pass-map arrows: outcome only (must not reuse HOME/AWAY).
PASS_COMPLETED_COLOR: Final[str] = "#2ca02c"
PASS_FAILED_COLOR: Final[str] = "#ff7f0e"

# Pass-heatmap grid (length × width in already-oriented StatsBomb space).
HEATMAP_BINS_X: Final[int] = 6
HEATMAP_BINS_Y: Final[int] = 5
HEATMAP_TOP_PLAYERS: Final[int] = 12
PITCH_BACKGROUND: Final[str] = "#0e1117"
RADAR_FACE: Final[str] = PITCH_BACKGROUND

# Expected-threat surface (16×12). Not a club colour and not HOME/AWAY or pass outcome.
XT_BINS_X: Final[int] = 16
XT_BINS_Y: Final[int] = 12
XT_SURFACE_GREEN: Final[str] = "#3DDC97"
XT_RATING_BAR: Final[str] = XT_SURFACE_GREEN
XT_POSITIVE: Final[str] = "#7DFFB3"
XT_NEGATIVE: Final[str] = "#E070A0"
XT_ZERO: Final[str] = "#c7d5cc"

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

PASS_LEGEND_CATEGORIES: Final[tuple[str, ...]] = (
    "completados",
    "fallidos",
)

PASS_LEGEND_LABELS_ES: Final[dict[str, str]] = {
    "completados": "Completados",
    "fallidos": "Fallidos",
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

# Passing-network markers (scatter ``s`` in pt²; edge ``linewidth`` in pt).
# Stroke/fill colour is the requested club primary — never HOME/AWAY.
NETWORK_NODE_SIZE_MIN: Final[float] = 90.0
NETWORK_NODE_SIZE_MAX: Final[float] = 400.0
NETWORK_EDGE_LW_MIN: Final[float] = 0.5
NETWORK_EDGE_LW_MAX: Final[float] = 9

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
STAMP_COLOR: Final[str] = "#f0c14b"
SCORE_UNAVAILABLE: Final[str] = "s/d"
TIROS_WORD: Final[str] = "tiros"
PASES_WORD: Final[str] = "pases"
CENTRALISATION_WORD: Final[str] = "centralización"
ATTACK_LABEL: Final[str] = "ataque"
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


def pass_outcome_color(*, completed: bool) -> str:
    """Return the stable pass-map colour for a completed or failed pass."""
    return PASS_COMPLETED_COLOR if completed else PASS_FAILED_COLOR


def pass_legend_label(category: str) -> str:
    """Spanish legend caption for a pass-outcome key."""
    return PASS_LEGEND_LABELS_ES.get(category, category)


def format_pass_legend_count(category: str, count: int) -> str:
    """``Completados (3)`` for the player pass map."""
    return f"{pass_legend_label(category)} ({count})"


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


def format_passes_total(count: int) -> str:
    """``7 pases`` under the player pass map."""
    return f"{count} {PASES_WORD}"


def format_heatmap_grid(bins_x: int, bins_y: int) -> str:
    """``6 × 5`` under a pass heatmap."""
    return f"{bins_x} × {bins_y}"


def format_matches_aggregated(count: int) -> str:
    """``2 partidos`` under a tournament heatmap."""
    return f"{count} partidos"


def heatmap_club_cmap(equipo: str) -> object:
    """Pitch background → club primary. MUST NOT use HOME/AWAY or pass-outcome colours."""
    from matplotlib.colors import LinearSegmentedColormap

    from lpf.analytics.data.team_colors import team_color

    primary = team_color(equipo, "primary")
    return LinearSegmentedColormap.from_list(
        f"pass_heatmap_{equipo}",
        [PITCH_BACKGROUND, primary],
        N=256,
    )


def format_network_passes_line(count: int, index: float) -> str:
    """``308 pases – 0.90 centralización`` under the club passing network."""
    return (
        f"{count} {PASES_WORD} {EN_DASH} {index:.2f} {CENTRALISATION_WORD}"
    )


def jornada_label(jornada: str) -> str:
    """Visible matchday: ``fecha 14``, or a knockout name unchanged."""
    if jornada.startswith("fecha-") and jornada[6:].isdigit():
        return f"fecha {int(jornada[6:])}"
    return jornada


def format_fixture_line(equipo_name: str, rival_name: str, fecha: str) -> str:
    """``Home FC – Away FC  fecha 14`` under the league line."""
    return f"{equipo_name} {EN_DASH} {rival_name}  {fecha}"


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


def legend_line_pass_counts(legend: dict[str, int]) -> str:
    """Pass-map legend items in display order."""
    return "   ".join(
        format_pass_legend_count(category, legend[category])
        for category in PASS_LEGEND_CATEGORIES
    )
