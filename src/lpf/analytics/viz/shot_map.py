"""Shot-map facade: orientation, vs-rival and player-tournament maps."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date
from typing import Any

from lpf.analytics.data.loader import DataLoader, data_root_error
from lpf.analytics.data.team_colors import player_colors, vs_rival_colors
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.analytics.naming import display_name_from_slug, year_from_torneo
from lpf.analytics.types import ShotMapResultDict, ShotMapScoresDict
from lpf.analytics.viz.crests import draw_crest
from lpf.analytics.viz.shot_outcomes import ShotOutcomeClassifier
from lpf.analytics.viz.style import (
    COVERAGE_INCOMPLETE_LABEL,
    FONT_FAMILY,
    FOOTER_SIZE,
    GOAL_MARKER_SIZE,
    LEAGUE_NAME,
    LEGEND_CATEGORIES,
    LEGEND_SIZE,
    MARKER_ZORDER,
    SHOT_MARKER_SIZE,
    SHOT_MARKERS,
    SIDELINE_SIZE,
    STAMP_COLOR,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    format_legend_count,
    format_legend_pair,
    format_official_score,
    format_shots_pair,
    format_shots_total,
    format_unlocated,
)

__all__ = [
    "ShotMap",
    "format_legend_count",
    "format_legend_pair",
    "format_official_score",
    "plot_x",
    "plot_y",
]
from lpf.core.coverage import Coverage, CoverageSummary, aggregate_coverage

_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def plot_x(x: float, *, venue: str) -> float:
    """Place a shot on the full pitch: home attacks left, away attacks right.

    The canonical ``x`` is already in the attacking frame, in metres. Home is
    mirrored so that side attacks toward ``x=0``; away keeps ``x`` unchanged.
    """
    if venue == "home":
        return PITCH_LENGTH - x
    return x


def plot_y(y: float, *, venue: str) -> float:
    """Keep left and right flanks consistent after home/away ``x`` orientation.

    The canonical ``y`` is in the attacking frame, in metres. Home mirrors
    ``x`` only. Away keeps ``x`` (attack to the right), so ``y`` is mirrored;
    otherwise a 3 and a 4 trade touchlines.
    """
    if venue == "home":
        return PITCH_WIDTH - y
    return y


def _require_fecha(fecha: str) -> None:
    if not _FECHA.match(fecha.strip()):
        raise ValueError(f"fecha inválida '{fecha}'; use YYYY-MM-DD")
    try:
        date.fromisoformat(fecha.strip())
    except ValueError as exc:
        raise ValueError(f"fecha inválida '{fecha}'; use YYYY-MM-DD") from exc


def _score_field(payload: dict[str, Any], key: str) -> int | None:
    value = payload.get(key)
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _summary_from_meta(coverage: Coverage) -> CoverageSummary:
    return CoverageSummary(
        complete=int(coverage is Coverage.complete),
        partial=int(coverage is Coverage.partial),
        missing=int(coverage is Coverage.missing),
        unknown=int(coverage is Coverage.unknown),
        total=1,
    )


def _cobertura_incompleta(summary: CoverageSummary) -> bool:
    return (summary.partial + summary.missing + summary.unknown) > 0


def _league_line(torneo: str) -> str:
    year = year_from_torneo(torneo)
    if year is not None:
        return f"{LEAGUE_NAME} — {year}"
    return display_name_from_slug(torneo)


def _stamp_incomplete_coverage(ax_head: Any) -> None:
    """Header stamp shared by shot maps and pass maps."""
    ax_head.text(
        0.5,
        0.02,
        COVERAGE_INCOMPLETE_LABEL,
        ha="center",
        va="bottom",
        color=STAMP_COLOR,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )


def _stamp_unlocated(ax_foot: Any, count: int) -> None:
    """Footer notice shared by shot maps and pass maps."""
    if not count:
        return
    ax_foot.text(
        0.5,
        0.08,
        format_unlocated(count),
        ha="center",
        va="center",
        color=STAMP_COLOR,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )


def _scatter_shots(
    pitch: Any,
    ax: Any,
    drawn: list[tuple[float, float, str, str]],
    *,
    colors: dict[str, str],
) -> None:
    grouped: dict[tuple[str, str], list[tuple[float, float]]] = defaultdict(list)
    for x_plot, y_plot, category, venue in drawn:
        grouped[(category, venue)].append((x_plot, y_plot))
    for (category, venue), points in grouped.items():
        xs, ys = zip(*points, strict=True)
        marker = SHOT_MARKERS[category]
        scatter_kw: dict[str, Any] = {
            "marker": marker,
            "c": colors[venue],
            "s": GOAL_MARKER_SIZE if category == "goles" else SHOT_MARKER_SIZE,
            "zorder": MARKER_ZORDER[category],
        }
        scatter_kw["edgecolors"] = _marker_edgecolor(colors[venue])
        scatter_kw["linewidth"] = 1
        pitch.scatter(list(xs), list(ys), ax=ax, **scatter_kw)


def _marker_edgecolor(fill: str) -> str:
    lowered = fill.lower()
    if fill == "white" or lowered in {"#fff", "#ffffff"}:
        return "black"
    return "white"


def _legend_handle(category: str, fill: str) -> Any:
    from matplotlib.lines import Line2D

    return Line2D(
        [0],
        [0],
        linestyle="None",
        marker=SHOT_MARKERS[category],
        color=fill,
        markerfacecolor=fill,
        markeredgecolor=_marker_edgecolor(fill),
        markeredgewidth=1.1,
        markersize=16 if category == "goles" else 12,
    )


def _place_outcome_legend(
    ax: Any,
    handles: list[Any],
    captions: list[str],
    *,
    y: float,
) -> None:
    ax.legend(
        handles,
        captions,
        loc="center",
        bbox_to_anchor=(0.5, y),
        ncol=len(LEGEND_CATEGORIES),
        frameon=False,
        fontsize=LEGEND_SIZE,
        labelcolor="white",
        handletextpad=0.35,
        columnspacing=1.15,
        labelspacing=0.85,
        borderaxespad=0.0,
        prop={"family": FONT_FAMILY, "size": LEGEND_SIZE},
    )


def _draw_split_outcome_legend(
    ax: Any,
    legend: dict[str, tuple[int, int]],
    colors: dict[str, str],
) -> None:
    """Two rows: home counts, then away counts, each in that side's colour.

    Matplotlib fills legends column-first. Interleaving home/away per
    category so ``ncol=5`` yields one venue per row.
    """
    handles: list[Any] = []
    captions: list[str] = []
    for category in LEGEND_CATEGORIES:
        for venue, side in (("home", 0), ("away", 1)):
            handles.append(_legend_handle(category, colors[venue]))
            captions.append(format_legend_count(category, legend[category][side]))
    _place_outcome_legend(ax, handles, captions, y=0.5)


def _new_shot_map_axes() -> tuple[Any, Any, Any, Any, Any]:
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    from lpf.analytics.viz.pitch import make_pitch

    fig = plt.figure(figsize=(10.5, 9.5), facecolor="#0e1117")
    grid = GridSpec(3, 1, height_ratios=[0.2, 1.0, 0.36], hspace=0.06, figure=fig)
    ax_head = fig.add_subplot(grid[0])
    ax_pitch = fig.add_subplot(grid[1])
    ax_foot = fig.add_subplot(grid[2])
    for axes in (ax_head, ax_foot):
        axes.set_xlim(0, 1)
        axes.set_ylim(0, 1)
        axes.axis("off")
        axes.set_facecolor("#0e1117")
    pitch = make_pitch()
    pitch.draw(ax=ax_pitch)
    return fig, ax_head, ax_pitch, ax_foot, pitch


def _club_venue(equipo: str, home_slug: str, away_slug: str) -> str | None:
    if equipo == home_slug:
        return "home"
    if equipo == away_slug:
        return "away"
    return None


def _draw_vs_rival(
    *,
    drawn: list[tuple[float, float, str, str]],
    legend: dict[str, tuple[int, int]],
    total_home: int,
    total_away: int,
    sin_ubicacion: int,
    scores: ShotMapScoresDict,
    cobertura_incompleta: bool,
    home_name: str,
    away_name: str,
    home_slug: str,
    away_slug: str,
    torneo: str,
) -> Any:

    home_color, away_color = vs_rival_colors(home_slug, away_slug)
    venue_colors = {"home": home_color, "away": away_color}

    fig, ax_head, ax_pitch, ax_foot, pitch = _new_shot_map_axes()
    _scatter_shots(pitch, ax_pitch, drawn, colors=venue_colors)

    ax_pitch.text(
        -7.5,
        40,
        home_name,
        rotation=90,
        ha="center",
        va="center",
        color="white",
        fontsize=SIDELINE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax_pitch.text(
        127.5,
        40,
        away_name,
        rotation=270,
        ha="center",
        va="center",
        color="white",
        fontsize=SIDELINE_SIZE,
        fontfamily=FONT_FAMILY,
    )

    draw_crest(ax_head, slug=home_slug, x=0.3, y=0.45, zoom=0.4)
    draw_crest(ax_head, slug=away_slug, x=0.7, y=0.45, zoom=0.4)
    ax_head.text(
        0.5,
        0.62,
        format_official_score(scores["score_home"], scores["score_away"]),
        ha="center",
        va="center",
        color="white",
        fontsize=TITLE_SIZE,
        fontfamily=FONT_FAMILY,
        fontweight="bold",
    )
    ax_head.text(
        0.5,
        0.22,
        _league_line(torneo),
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    if cobertura_incompleta:
        _stamp_incomplete_coverage(ax_head)

    ax_foot.text(
        0.5,
        0.86,
        format_shots_pair(total_home, total_away),
        ha="center",
        va="center",
        color="white",
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    _draw_split_outcome_legend(ax_foot, legend, venue_colors)
    _stamp_unlocated(ax_foot, sin_ubicacion)
    return fig


def _draw_player(
    *,
    drawn: list[tuple[float, float, str, str]],
    legend: dict[str, tuple[int, int]],
    total_shots: int,
    sin_ubicacion: int,
    cobertura_incompleta: bool,
    jugador_name: str,
    torneo: str,
    equipo: str,
) -> Any:
    fig, ax_head, ax_pitch, ax_foot, pitch = _new_shot_map_axes()
    venue_colors = player_colors(equipo)
    _scatter_shots(pitch, ax_pitch, drawn, colors=venue_colors)

    ax_pitch.text(
        -7.5,
        40,
        "Como local",
        rotation=90,
        ha="center",
        va="center",
        color="white",
        fontsize=SIDELINE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax_pitch.text(
        127.5,
        40,
        "Como visitante",
        rotation=270,
        ha="center",
        va="center",
        color="white",
        fontsize=SIDELINE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax_head.text(
        0.5,
        0.62,
        jugador_name,
        ha="center",
        va="center",
        color="white",
        fontsize=TITLE_SIZE,
        fontfamily=FONT_FAMILY,
        fontweight="bold",
    )
    ax_head.text(
        0.5,
        0.22,
        _league_line(torneo),
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    if cobertura_incompleta:
        _stamp_incomplete_coverage(ax_head)

    ax_foot.text(
        0.5,
        0.86,
        format_shots_total(total_shots),
        ha="center",
        va="center",
        color="white",
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    _draw_split_outcome_legend(ax_foot, legend, venue_colors)
    _stamp_unlocated(ax_foot, sin_ubicacion)
    draw_crest(ax_head, slug=equipo, x=0.3, y=0.45, zoom=0.4)
    return fig


class ShotMap:
    """One capability, two entries."""

    def vs_rival(
        self,
        *,
        torneo: str,
        equipo: str,
        rival: str,
        fecha: str,
    ) -> ShotMapResultDict:
        """Map both clubs in one match. Home attacks left, away right."""
        _require_fecha(fecha)
        loader = DataLoader.get_instance()
        matches = loader.find_matches(
            torneo,
            equipo,
            rival=rival,
            kickoff_date=fecha,
        )
        if not matches:
            raise data_root_error(
                f"No match for torneo='{torneo}' equipo='{equipo}' "
                f"rival='{rival}' fecha='{fecha}'"
            )
        if len(matches) > 1:
            raise ValueError(
                f"Ambiguous fixture for torneo='{torneo}' equipo='{equipo}' "
                f"rival='{rival}' fecha='{fecha}'"
            )
        meta = matches[0]
        payload = json.loads(meta.file_path.read_text(encoding="utf-8"))
        events = loader.load_full_match_events(meta)
        venues = loader.venue_slugs(meta)
        if venues is None:
            raise ValueError(
                f"Match '{meta.match_id}' is missing home_team/away_team names"
            )
        home_slug, away_slug = venues
        if equipo not in {home_slug, away_slug, meta.team, meta.rival}:
            raise ValueError(
                f"equipo '{equipo}' does not participate in this fixture"
            )

        home_id = loader.team_id_for_match(meta, home_slug)
        away_id = loader.team_id_for_match(meta, away_slug)
        classifier = ShotOutcomeClassifier()
        shots: list[CanonicalEvent] = classifier.select_shots(events)

        counts: dict[str, list[int]] = {cat: [0, 0] for cat in LEGEND_CATEGORIES}
        sin_ubicacion = 0
        drawn: list[tuple[float, float, str, str]] = []
        for shot in shots:
            if shot.team_id == home_id:
                venue = "home"
                side = 0
            elif shot.team_id == away_id:
                venue = "away"
                side = 1
            else:
                continue
            if not shot.located:
                sin_ubicacion += 1
                continue
            category = classifier.classify(shot)
            counts[category][side] += 1
            drawn.append(
                (
                    plot_x(shot.x, venue=venue),
                    plot_y(shot.y, venue=venue),
                    category,
                    venue,
                )
            )

        legend = {cat: (counts[cat][0], counts[cat][1]) for cat in LEGEND_CATEGORIES}
        total_home = sum(pair[0] for pair in legend.values())
        total_away = sum(pair[1] for pair in legend.values())
        scores = ShotMapScoresDict(
            score_home=_score_field(payload, "score_home"),
            score_away=_score_field(payload, "score_away"),
        )
        coverage = _summary_from_meta(meta.coverage)
        incomplete = _cobertura_incompleta(coverage)
        home_name = str(payload.get("home_team") or display_name_from_slug(home_slug))
        away_name = str(payload.get("away_team") or display_name_from_slug(away_slug))

        figure = _draw_vs_rival(
            drawn=drawn,
            legend=legend,
            total_home=total_home,
            total_away=total_away,
            sin_ubicacion=sin_ubicacion,
            scores=scores,
            cobertura_incompleta=incomplete,
            home_name=home_name,
            away_name=away_name,
            home_slug=home_slug,
            away_slug=away_slug,
            torneo=torneo,
        )
        return ShotMapResultDict(
            figure=figure,
            scope="match-vs-rival",
            legend=legend,
            sin_ubicacion=sin_ubicacion,
            coverage=coverage,
            scores=scores,
            total_shots_home=total_home,
            total_shots_away=total_away,
            cobertura_incompleta=incomplete,
        )

    def player(
        self,
        *,
        torneo: str,
        equipo: str,
        jugador: str,
    ) -> ShotMapResultDict:
        """Map one player's shots for a club in one tournament."""
        from lpf.analytics.data.player_registry import PlayerRegistry

        loader = DataLoader.get_instance()
        matches = loader.find_matches(torneo, equipo)
        if not matches:
            raise data_root_error(
                f"No events for equipo='{equipo}' torneo='{torneo}'"
            )

        events_by_match: list[tuple[Any, list[CanonicalEvent]]] = []
        all_events: list[CanonicalEvent] = []
        for meta in matches:
            events = loader.load_full_match_events(meta)
            events_by_match.append((meta, events))
            all_events.extend(events)

        years = {
            int(meta.kickoff_date[:4])
            for meta in matches
            if len(meta.kickoff_date) >= 4 and meta.kickoff_date[:4].isdigit()
        }
        registry = PlayerRegistry.get_instance()
        try:
            jugador_id, jugador_name = registry.resolve_jugador(
                jugador, all_events, years=years or None
            )
        except FileNotFoundError:
            jugador_id, jugador_name = registry.resolve_jugador(
                jugador, all_events, years=None
            )

        classifier = ShotOutcomeClassifier()
        counts: dict[str, list[int]] = {cat: [0, 0] for cat in LEGEND_CATEGORIES}
        sin_ubicacion = 0
        drawn: list[tuple[float, float, str, str]] = []

        for meta, events in events_by_match:
            venues = loader.venue_slugs(meta)
            if venues is None:
                continue
            home_slug, away_slug = venues
            club_venue = _club_venue(equipo, home_slug, away_slug)
            if club_venue is None:
                continue
            club_slug = home_slug if club_venue == "home" else away_slug
            try:
                club_id = loader.team_id_for_match(meta, club_slug)
            except ValueError:
                continue
            for shot in classifier.select_shots(events):
                if shot.player_id != jugador_id or shot.team_id != club_id:
                    continue
                if not shot.located:
                    sin_ubicacion += 1
                    continue
                category = classifier.classify(shot)
                side = 0 if club_venue == "home" else 1
                counts[category][side] += 1
                drawn.append(
                    (
                        plot_x(shot.x, venue=club_venue),
                        plot_y(shot.y, venue=club_venue),
                        category,
                        club_venue,
                    )
                )

        coverage = aggregate_coverage([meta.coverage for meta in matches])
        incomplete = _cobertura_incompleta(coverage)
        legend_pairs = {
            cat: (counts[cat][0], counts[cat][1]) for cat in LEGEND_CATEGORIES
        }
        legend_totals = {cat: sum(pair) for cat, pair in legend_pairs.items()}
        total_shots = sum(legend_totals.values())
        figure = _draw_player(
            drawn=drawn,
            legend=legend_pairs,
            total_shots=total_shots,
            sin_ubicacion=sin_ubicacion,
            cobertura_incompleta=incomplete,
            jugador_name=jugador_name,
            torneo=torneo,
            equipo=equipo,
        )
        return ShotMapResultDict(
            figure=figure,
            scope="player-tournament",
            legend=legend_totals,
            sin_ubicacion=sin_ubicacion,
            coverage=coverage,
            scores=ShotMapScoresDict(score_home=None, score_away=None),
            total_shots=total_shots,
            cobertura_incompleta=incomplete,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
        )
