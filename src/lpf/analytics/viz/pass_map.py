"""Player pass-map visualisation. Imported lazily via ``lpf.analytics``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from lpf.analytics.analysis.passes import PassAnalyzer
from lpf.analytics.data.loader import DataLoader, MatchMeta
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.types import PassMapResultDict
from lpf.analytics.viz.chrome import (
    attack_direction,
    club_venue,
    cobertura_incompleta,
    league_line,
    stamp_incomplete_coverage,
    stamp_unlocated,
    summary_from_meta,
)
from lpf.analytics.viz.crests import draw_crest
from lpf.analytics.viz.pitch import plot_x, plot_y
from lpf.analytics.viz.pitch_card import PitchCard, Sideline, ZoneTarget
from lpf.analytics.viz.pitch_layout import StandardPitchLayout
from lpf.analytics.viz.style import (
    FONT_FAMILY,
    FOOTER_SIZE,
    LEGEND_SIZE,
    PASS_LEGEND_CATEGORIES,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    format_fixture_line,
    format_pass_legend_count,
    format_passes_total,
    jornada_label,
)


class PassMap:
    """One match, one player's open-play passes (origin + trajectory)."""

    def player(
        self,
        *,
        meta: MatchMeta,
        jugador: str,
        equipo: str,
    ) -> PassMapResultDict:
        """Draw one player's passes in one fixture. Does not write files."""
        from lpf.analytics.data.player_registry import PlayerRegistry
        from lpf.analytics.naming import display_name_from_slug

        loader = DataLoader.get_instance()
        rival = meta.opponent_of(equipo)
        events = loader.load_full_match_events(meta)
        venues = loader.venue_slugs(meta)
        if venues is None:
            raise ValueError(
                f"Match '{meta.match_id}' is missing home_team/away_team names"
            )
        home_slug, away_slug = venues
        venue = club_venue(equipo, home_slug, away_slug)
        if venue is None:
            raise ValueError(
                f"equipo '{equipo}' does not participate in this fixture"
            )
        club_slug = home_slug if venue == "home" else away_slug
        club_id = loader.team_id_for_match(meta, club_slug)

        years: set[int] | None = None
        if len(meta.kickoff_date) >= 4 and meta.kickoff_date[:4].isdigit():
            years = {int(meta.kickoff_date[:4])}
        registry = PlayerRegistry.get_instance()
        try:
            jugador_id, jugador_name = registry.resolve_jugador(
                jugador, events, years=years
            )
        except FileNotFoundError:
            jugador_id, jugador_name = registry.resolve_jugador(
                jugador, events, years=None
            )

        drawn: list[tuple[float, float, float, float, bool]] = []
        legend = {category: 0 for category in PASS_LEGEND_CATEGORIES}
        sin_ubicacion = 0
        for event in events:
            if event.type_name != "pass":
                continue
            if event.player_id != jugador_id or event.team_id != club_id:
                continue
            if event.from_set_piece:
                continue
            if not PassAnalyzer.is_drawable_pass(event):
                sin_ubicacion += 1
                continue
            completed = PassAnalyzer._is_completed(event)
            category = "completados" if completed else "fallidos"
            legend[category] += 1
            drawn.append(
                (
                    plot_x(event.x, venue=venue),
                    plot_y(event.y, venue=venue),
                    plot_x(event.end_x, venue=venue),
                    plot_y(event.end_y, venue=venue),
                    completed,
                )
            )

        coverage = summary_from_meta(meta.coverage)
        incomplete = cobertura_incompleta(coverage)
        home_name = display_name_from_slug(home_slug)
        away_name = display_name_from_slug(away_slug)
        data = _PassMapDraw(
            drawn=drawn,
            legend=legend,
            total_passes=sum(legend.values()),
            sin_ubicacion=sin_ubicacion,
            cobertura_incompleta=incomplete,
            jugador_name=jugador_name,
            anio=meta.anio,
            equipo=equipo,
            club_venue=venue,
            home_name=home_name,
            away_name=away_name,
            fixture_line=format_fixture_line(
                display_name_from_slug(equipo),
                display_name_from_slug(rival),
                jornada_label(meta.jornada),
            ),
        )
        figure = (
            PitchCard(StandardPitchLayout())
            .side_left(Sideline(away_name))
            .side_right(Sideline(home_name))
            .title(PassMapTitle(data))
            .content(PassMapArrows(data))
            .foot(PassMapFoot(data))
            .figure()
        )
        return PassMapResultDict(
            figure=figure,
            scope="player-match",
            legend=legend,
            total_passes=sum(legend.values()),
            sin_ubicacion=sin_ubicacion,
            coverage=coverage,
            cobertura_incompleta=incomplete,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
        )


def _club_pass_colors(equipo: str) -> dict[str, str]:
    """Completed = club primary; failed = club secondary."""
    return {
        "completados": team_color(equipo, "primary"),
        "fallidos": team_color(equipo, "secondary"),
    }


@dataclass(frozen=True)
class _PassMapDraw:
    drawn: list[tuple[float, float, float, float, bool]]
    legend: dict[str, int]
    total_passes: int
    sin_ubicacion: int
    cobertura_incompleta: bool
    jugador_name: str
    anio: str
    equipo: str
    club_venue: str
    home_name: str
    away_name: str
    fixture_line: str


class PassMapTitle:
    def __init__(self, data: _PassMapDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        ax.text(
            0.5,
            0.62,
            data.jugador_name,
            ha="center",
            va="center",
            color="white",
            fontsize=TITLE_SIZE,
            fontfamily=FONT_FAMILY,
            fontweight="bold",
        )
        ax.text(
            0.5,
            0.33,
            league_line(data.anio),
            ha="center",
            va="center",
            color="#c7d5cc",
            fontsize=SUBTITLE_SIZE,
            fontfamily=FONT_FAMILY,
        )
        ax.text(
            0.5,
            0.11,
            data.fixture_line,
            ha="center",
            va="center",
            color="#c7d5cc",
            fontsize=SUBTITLE_SIZE,
            fontfamily=FONT_FAMILY,
        )
        if data.cobertura_incompleta:
            stamp_incomplete_coverage(ax)
        draw_crest(ax, slug=data.equipo, x=0.05, y=0.45, zoom=0.4, anio=data.anio)


class PassMapArrows:
    def __init__(self, data: _PassMapDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        _draw_pass_arrows(
            target.pitch,
            target.ax,
            self.data.drawn,
            colors=_club_pass_colors(self.data.equipo),
        )


class PassMapFoot:
    def __init__(self, data: _PassMapDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        attack_direction(ax, attacks_left=data.club_venue == "home")
        ax.text(
            0.5,
            0.67,
            format_passes_total(data.total_passes),
            ha="center",
            va="center",
            color="white",
            fontsize=FOOTER_SIZE,
            fontfamily=FONT_FAMILY,
        )
        _draw_pass_outcome_legend(
            ax,
            data.legend,
            colors=_club_pass_colors(data.equipo),
        )
        stamp_unlocated(ax, data.sin_ubicacion)


def _draw_pass_outcome_legend(
    ax: Any,
    legend: dict[str, int],
    *,
    colors: dict[str, str],
) -> None:
    from matplotlib.lines import Line2D

    handles: list[Any] = []
    captions: list[str] = []
    for category in PASS_LEGEND_CATEGORIES:
        color = colors[category]
        handles.append(
            Line2D(
                [0],
                [0],
                color=color,
                marker="o",
                linestyle="-",
                markersize=8,
                linewidth=2.0,
            )
        )
        captions.append(format_pass_legend_count(category, legend[category]))
    ax.legend(
        handles,
        captions,
        loc="center",
        bbox_to_anchor=(0.5, 0.5),
        ncol=len(PASS_LEGEND_CATEGORIES),
        frameon=False,
        fontsize=LEGEND_SIZE,
        labelcolor="white",
        handletextpad=0.35,
        columnspacing=1.15,
        borderaxespad=0.0,
        prop={"family": FONT_FAMILY, "size": LEGEND_SIZE},
    )


def _draw_pass_arrows(
    pitch: Any,
    ax: Any,
    drawn: list[tuple[float, float, float, float, bool]],
    *,
    colors: dict[str, str],
) -> None:
    for completed in (True, False):
        subset = [row for row in drawn if row[4] is completed]
        if not subset:
            continue
        color = colors["completados" if completed else "fallidos"]
        x_start = [row[0] for row in subset]
        y_start = [row[1] for row in subset]
        x_end = [row[2] for row in subset]
        y_end = [row[3] for row in subset]
        pitch.arrows(
            x_start,
            y_start,
            x_end,
            y_end,
            ax=ax,
            color=color,
            width=1.5,
            headwidth=8,
            headlength=5,
            zorder=3,
        )
        pitch.scatter(
            x_start,
            y_start,
            ax=ax,
            s=150,
            color=color,
            alpha=0.5,
            edgecolors="white",
            zorder=4,
            linewidths=0.5,
        )
