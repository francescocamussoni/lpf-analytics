"""Player pass-map visualisation. Imported lazily via ``lpf.analytics``."""

from __future__ import annotations

from typing import Any

from lpf.analytics.analysis.passes import PassAnalyzer
from lpf.analytics.data.loader import DataLoader, data_root_error
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.types import PassMapResultDict
from lpf.analytics.viz.shot_map import (
    _cobertura_incompleta,
    _club_venue,
    _league_line,
    _new_shot_map_axes,
    _require_fecha,
    _stamp_incomplete_coverage,
    _stamp_unlocated,
    _summary_from_meta,
    plot_x,
    plot_y,
)
from lpf.analytics.viz.style import (
    ATTACK_LABEL,
    FONT_FAMILY,
    FOOTER_SIZE,
    LEGEND_SIZE,
    PASS_LEGEND_CATEGORIES,
    SIDELINE_SIZE,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    format_fixture_line,
    format_pass_legend_count,
    format_passes_total,
)
from lpf.analytics.viz.crests import draw_crest


class PassMap:
    """One match, one player's open-play passes (origin + trajectory)."""

    def player(
        self,
        *,
        torneo: str,
        equipo: str,
        rival: str,
        fecha: str,
        jugador: str,
    ) -> PassMapResultDict:
        """Draw one player's passes in one fixture. Does not write files."""
        from lpf.analytics.data.player_registry import PlayerRegistry
        from lpf.analytics.naming import display_name_from_slug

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
        events = loader.load_full_match_events(meta)
        venues = loader.venue_slugs(meta)
        if venues is None:
            raise ValueError(
                f"Match '{meta.match_id}' is missing home_team/away_team names"
            )
        home_slug, away_slug = venues
        club_venue = _club_venue(equipo, home_slug, away_slug)
        if club_venue is None:
            raise ValueError(
                f"equipo '{equipo}' does not participate in this fixture"
            )
        club_slug = home_slug if club_venue == "home" else away_slug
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
                    plot_x(event.x, venue=club_venue),
                    plot_y(event.y, venue=club_venue),
                    plot_x(event.end_x, venue=club_venue),
                    plot_y(event.end_y, venue=club_venue),
                    completed,
                )
            )

        coverage = _summary_from_meta(meta.coverage)
        incomplete = _cobertura_incompleta(coverage)
        figure = _draw_player_passes(
            drawn=drawn,
            legend=legend,
            total_passes=sum(legend.values()),
            sin_ubicacion=sin_ubicacion,
            cobertura_incompleta=incomplete,
            jugador_name=jugador_name,
            torneo=torneo,
            equipo=equipo,
            club_venue=club_venue,
            home_name=display_name_from_slug(home_slug),
            away_name=display_name_from_slug(away_slug),
            fixture_line=format_fixture_line(
                display_name_from_slug(equipo),
                display_name_from_slug(rival),
                fecha,
            ),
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


def _draw_player_passes(
    *,
    drawn: list[tuple[float, float, float, float, bool]],
    legend: dict[str, int],
    total_passes: int,
    sin_ubicacion: int,
    cobertura_incompleta: bool,
    jugador_name: str,
    torneo: str,
    equipo: str,
    club_venue: str,
    home_name: str,
    away_name: str,
    fixture_line: str,
) -> Any:
    colors = _club_pass_colors(equipo)
    fig, ax_head, ax_pitch, ax_foot, pitch = _new_shot_map_axes()
    _draw_pass_arrows(pitch, ax_pitch, drawn, colors=colors)

    ax_pitch.text(
        -7.5,
        40,
        away_name,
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
        home_name,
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
        0.33,
        _league_line(torneo),
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax_head.text(
        0.5,
        0.14,
        fixture_line,
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    if cobertura_incompleta:
        _stamp_incomplete_coverage(ax_head)

    _draw_attack_direction(ax_foot, attacks_left=club_venue == "home")
    ax_foot.text(
        0.5,
        0.70,
        format_passes_total(total_passes),
        ha="center",
        va="center",
        color="white",
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    _draw_pass_outcome_legend(ax_foot, legend, colors=colors)
    _stamp_unlocated(ax_foot, sin_ubicacion)
    draw_crest(ax_head, slug=equipo, x=0.05, y=0.45, zoom=0.4)
    return fig


def _draw_attack_direction(ax: Any, *, attacks_left: bool) -> None:
    """Arrow under the pitch: home attacks left, away attacks right."""
    y = 0.96
    start, end = (0.62, 0.38) if attacks_left else (0.38, 0.62)
    ax.annotate(
        "",
        xy=(end, y),
        xytext=(start, y),
        xycoords="axes fraction",
        textcoords="axes fraction",
        arrowprops={
            "arrowstyle": "-|>",
            "color": "#c7d5cc",
            "lw": 1.6,
            "mutation_scale": 14,
        },
        annotation_clip=False,
    )
    ax.text(
        0.5,
        0.86,
        ATTACK_LABEL,
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )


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
