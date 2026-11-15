"""Action-based expected-threat figures.

Adaptation Notes
----------------
Attack always to the right for the chain owner. Club colours for passes;
distinct shot colour; carries share pass colour with a dotted stroke.
Line width and labels scale with threat. Does not refit.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from lpf.analytics.analysis.action_xt_chains import (
    PossessionChain,
    get_chain_by_rank,
    list_ranked_chains,
)
from lpf.analytics.models.action_xt import ActionThreatModel
from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.analytics.models.xt import format_published
from lpf.analytics.types import (
    ActionXTBarsResultDict,
    ActionXTChainPlotResultDict,
    ActionXTChainPlotsResultDict,
)
from lpf.analytics.viz.crests import draw_crest
from lpf.analytics.viz.hbar import BarHeader, club_bar_color, draw_ranked_bars
from lpf.analytics.viz.chrome import league_line
from lpf.analytics.viz.pitch_card import PitchCard, ZoneTarget
from lpf.analytics.viz.pitch_layout import ChainPitchLayout
from lpf.analytics.viz.style import (
    FONT_FAMILY,
    LEGEND_SIZE,
    PITCH_BACKGROUND,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    XT_ZERO,
    format_fixture_line,
    jornada_label,
)

_KIND_ES = {
    "pass": "Pase",
    "carry": "Conducción",
    "shot": "Remate",
}


def _attack_right(
    x0: float, y0: float, x1: float, y1: float, *, flip: bool
) -> tuple[float, float, float, float]:
    if not flip:
        return x0, y0, x1, y1
    return (
        PITCH_LENGTH - x0,
        PITCH_WIDTH - y0,
        PITCH_LENGTH - x1,
        PITCH_WIDTH - y1,
    )


def _shirt_label(player_id: str | None, *, year: int | None) -> str | None:
    """Return ``#N`` for a player when the squad shirt number is known."""
    if not player_id:
        return None
    from lpf.analytics.data.player_registry import PlayerRegistry

    registry = PlayerRegistry.get_instance()
    info = registry.get_info(player_id, year) if year is not None else None
    if info is None or info.shirt_number is None:
        return None
    return f"#{int(info.shirt_number)}"


def _club_display(slug: str | None, *, year: int | None) -> str:
    if not slug:
        return "—"
    from lpf.analytics.data.team_registry import TeamRegistry

    return TeamRegistry.get_instance().display_name_for_slug(slug, year)


def _shirt_number(player_id: str | None, *, year: int | None) -> str | None:
    """Return bare jersey digits for circle labels (Opta-style)."""
    label = _shirt_label(player_id, year=year)
    return label.lstrip("#") if label else None


def _draw_threat_along_line(
    ax: Any,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    value: float,
    *,
    color: str,
    offset_m: float = 1.8,
) -> None:
    """Place published threat parallel to the segment, slightly above it."""
    import math

    dx = x1 - x0
    dy = y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return
    angle = math.degrees(math.atan2(dy, dx))
    # Keep glyphs upright for readability.
    if angle > 90.0 or angle < -90.0:
        angle -= 180.0 if angle > 0 else -180.0
    # Perpendicular unit vector; prefer the side pointing "up" on the pitch.
    px, py = -dy / length, dx / length
    if py < 0:
        px, py = -px, -py
    ax.text(
        (x0 + x1) / 2 + px * offset_m,
        (y0 + y1) / 2 + py * offset_m,
        format_published(value),
        color=color,
        fontsize=8,
        fontfamily=FONT_FAMILY,
        fontweight="bold",
        ha="center",
        va="center",
        rotation=angle,
        rotation_mode="anchor",
        zorder=4,
    )


def _draw_shirt_circle(
    ax: Any,
    x: float,
    y: float,
    number: str,
    *,
    edge: str,
    face: str,
    text_color: str,
) -> None:
    ax.scatter(
        [x],
        [y],
        s=220,
        facecolors=face,
        edgecolors=edge,
        linewidths=1.6,
        zorder=6,
    )
    ax.text(
        x,
        y,
        number,
        ha="center",
        va="center",
        color=text_color,
        fontsize=8,
        fontfamily=FONT_FAMILY,
        fontweight="bold",
        zorder=7,
    )


def _draw_chain_legend(
    ax: Any,
    *,
    pass_color: str,
    shot_color: str,
) -> None:
    from matplotlib.lines import Line2D

    handles = [
        Line2D(
            [0],
            [0],
            color=pass_color,
            marker="o",
            markersize=8,
            markerfacecolor=pass_color,
            markeredgecolor=pass_color,
            linestyle="-",
            linewidth=2.0,
            label="Inicio",
        ),
        Line2D(
            [0],
            [0],
            color=shot_color,
            marker="o",
            markersize=8,
            markerfacecolor=shot_color,
            markeredgecolor=shot_color,
            linestyle="None",
            label="Remate",
        ),
        Line2D(
            [0],
            [0],
            color=pass_color,
            linestyle="-",
            linewidth=2.2,
            label="Pase",
        ),
        Line2D(
            [0],
            [0],
            color=pass_color,
            linestyle=":",
            linewidth=2.2,
            label="Conducción",
        ),
    ]
    ax.legend(
        handles=handles,
        loc="center",
        bbox_to_anchor=(0.5, 0.5),
        ncol=4,
        frameon=False,
        fontsize=LEGEND_SIZE,
        labelcolor="white",
        handletextpad=0.35,
        columnspacing=1.35,
        borderaxespad=0.0,
        prop={"family": FONT_FAMILY, "size": LEGEND_SIZE},
    )


def _action_clock_seconds(action: Any) -> int:
    return int(action.minute) * 60 + int(action.second)


def _chain_metrics(chain: PossessionChain) -> list[tuple[str, str]]:
    """Spanish metric rows, including Opta-style speeds when the clock advances."""
    import math

    actions = [a for a in chain.actions if a.kind in {"pass", "carry", "shot"}]
    n_passes = sum(1 for a in actions if a.kind == "pass")
    path = 0.0
    for action in actions:
        path += math.hypot(action.x1 - action.x0, action.y1 - action.y0)
    if actions:
        direct = math.hypot(
            actions[-1].x1 - actions[0].x0,
            actions[-1].y1 - actions[0].y0,
        )
        directness = direct / path if path > 1e-9 else 0.0
        start_kind = _KIND_ES.get(actions[0].kind, actions[0].kind)
        end_kind = _KIND_ES.get(actions[-1].kind, actions[-1].kind)
        # Prefer first/last pass or shot clocks (carries inherit prior pass time).
        timed = [a for a in actions if a.kind in {"pass", "shot"}] or actions
        duration = max(
            0,
            _action_clock_seconds(timed[-1]) - _action_clock_seconds(timed[0]),
        )
    else:
        direct = 0.0
        directness = 0.0
        start_kind = "—"
        end_kind = "—"
        duration = 0

    if duration > 0:
        speed = f"{path / duration:.2f}"
        direct_speed = f"{direct / duration:.2f}"
        duration_label = f"{duration:.2f}"
    else:
        speed = "—"
        direct_speed = "—"
        duration_label = "—"

    xg_value = (
        format_published(chain.shot_xg) if chain.shot_end else "—"
    )
    return [
        ("Tipo de evento inicial", start_kind),
        ("Tipo de evento final", end_kind),
        ("Pases en la secuencia", str(n_passes)),
        ("Número de eventos", str(len(actions))),
        ("Velocidad directa (m/s)", direct_speed),
        ("Velocidad (m/s)", speed),
        ("Tiempo de secuencia (s)", duration_label),
        ("Directness", f"{directness:.2f}"),
        ("Longitud (m)", f"{path:.2f}"),
        ("xG del remate", xg_value),
        ("Peligro", format_published(chain.danger)),
    ]


def _draw_metrics_table(ax: Any, rows: list[tuple[str, str]]) -> None:
    """Opta-style metric panel on the right."""
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    top, bottom, left, right = 0.98, 0.02, 0.02, 0.98
    ax.plot([left, right], [top, top], color="#c7d5cc", lw=1.0, clip_on=False)
    ax.plot([left, right], [bottom, bottom], color="#c7d5cc", lw=1.0, clip_on=False)
    ax.plot([left, left], [bottom, top], color="#c7d5cc", lw=1.0, clip_on=False)
    ax.plot([right, right], [bottom, top], color="#c7d5cc", lw=1.0, clip_on=False)

    header_y = 0.93
    ax.text(
        0.08,
        header_y,
        "Métrica",
        ha="left",
        va="center",
        color="white",
        fontsize=11,
        fontfamily=FONT_FAMILY,
        fontweight="bold",
    )
    ax.text(
        0.92,
        header_y,
        "Valor",
        ha="right",
        va="center",
        color="white",
        fontsize=11,
        fontfamily=FONT_FAMILY,
        fontweight="bold",
    )
    ax.plot([left, right], [0.88, 0.88], color="#c7d5cc", lw=0.8, clip_on=False)

    n = max(len(rows), 1)
    span = 0.88 - bottom - 0.02
    for index, (metric, value) in enumerate(rows):
        y = 0.84 - (index + 0.5) * (span / n)
        ax.text(
            0.08,
            y,
            metric,
            ha="left",
            va="center",
            color="#c7d5cc",
            fontsize=10,
            fontfamily=FONT_FAMILY,
        )
        ax.text(
            0.92,
            y,
            value,
            ha="right",
            va="center",
            color="white",
            fontsize=10,
            fontfamily=FONT_FAMILY,
            fontweight="bold",
        )


@dataclass
class _ChainDraw:
    chain: PossessionChain
    club_slug: str | None
    rival_slug: str | None
    pass_color: str
    shot_color: str
    flip: bool
    year: int | None


class ChainMarks:
    def __init__(self, data: _ChainDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        data = self.data
        valued = [a for a in data.chain.actions if a.kind in {"pass", "carry"}]
        max_threat = max((a.threat for a in valued), default=0.0) or 1.0
        first_action = True

        for action in data.chain.actions:
            x0, y0, x1, y1 = _attack_right(
                action.x0, action.y0, action.x1, action.y1, flip=data.flip
            )
            number = _shirt_number(action.player_id, year=data.year)
            if action.kind == "pass":
                width = 1.0 + 9.0 * (action.threat / max_threat)
                target.pitch.arrows(
                    x0,
                    y0,
                    x1,
                    y1,
                    ax=target.ax,
                    color=data.pass_color,
                    width=width,
                    alpha=0.85,
                    zorder=3,
                )
                _draw_threat_along_line(
                    target.ax, x0, y0, x1, y1, action.threat, color=data.pass_color
                )
                if number:
                    if first_action:
                        _draw_shirt_circle(
                            target.ax,
                            x0,
                            y0,
                            number,
                            edge=data.pass_color,
                            face=data.pass_color,
                            text_color=PITCH_BACKGROUND,
                        )
                    else:
                        _draw_shirt_circle(
                            target.ax,
                            x0,
                            y0,
                            number,
                            edge=data.pass_color,
                            face=PITCH_BACKGROUND,
                            text_color=data.pass_color,
                        )
            elif action.kind == "carry":
                width = 1.0 + 9.0 * (action.threat / max_threat)
                target.pitch.lines(
                    x0,
                    y0,
                    x1,
                    y1,
                    ax=target.ax,
                    color=data.pass_color,
                    lw=width,
                    ls="dotted",
                    zorder=2,
                )
                _draw_threat_along_line(
                    target.ax, x0, y0, x1, y1, action.threat, color=data.pass_color
                )
                if number:
                    if first_action:
                        _draw_shirt_circle(
                            target.ax,
                            x0,
                            y0,
                            number,
                            edge=data.pass_color,
                            face=data.pass_color,
                            text_color=PITCH_BACKGROUND,
                        )
                    else:
                        _draw_shirt_circle(
                            target.ax,
                            x0,
                            y0,
                            number,
                            edge=data.pass_color,
                            face=PITCH_BACKGROUND,
                            text_color=data.pass_color,
                        )
            elif action.kind == "shot":
                target.pitch.arrows(
                    x0,
                    y0,
                    x1,
                    y1,
                    ax=target.ax,
                    color=data.shot_color,
                    width=3.0,
                    alpha=0.95,
                    zorder=4,
                )
                if action.threat > 0:
                    _draw_threat_along_line(
                        target.ax, x0, y0, x1, y1, action.threat, color=data.shot_color
                    )
                if number:
                    _draw_shirt_circle(
                        target.ax,
                        x0,
                        y0,
                        number,
                        edge=data.shot_color,
                        face=data.shot_color,
                        text_color=PITCH_BACKGROUND,
                    )
            if action.kind in {"pass", "carry", "shot"}:
                first_action = False


class ChainFoot:
    def __init__(self, data: _ChainDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        _draw_chain_legend(
            target.ax,
            pass_color=self.data.pass_color,
            shot_color=self.data.shot_color,
        )


class ChainMetrics:
    def __init__(self, data: _ChainDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        _draw_metrics_table(target.ax, _chain_metrics(self.data.chain))


class ChainTitle:
    def __init__(self, data: _ChainDraw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        club_name = _club_display(data.club_slug, year=data.year)
        if data.rival_slug:
            fixture_line = (
                f"vs {_club_display(data.rival_slug, year=data.year)}"
                f"  ·  Minuto {data.chain.start_minute}"
            )
        else:
            fixture_line = f"Minuto {data.chain.start_minute}"
        ax.text(
            0.5, 0.62, club_name,
            ha="center", va="center", color="white",
            fontsize=TITLE_SIZE, fontfamily=FONT_FAMILY, fontweight="bold",
        )
        ax.text(
            0.5, 0.33, league_line(data.chain.anio),
            ha="center", va="center", color="#c7d5cc",
            fontsize=SUBTITLE_SIZE, fontfamily=FONT_FAMILY,
        )
        ax.text(
            0.5, 0.11, fixture_line,
            ha="center", va="center", color="#c7d5cc",
            fontsize=SUBTITLE_SIZE, fontfamily=FONT_FAMILY,
        )
        if data.club_slug:
            draw_crest(
                ax, slug=data.club_slug, x=0.05, y=0.45, zoom=0.4, anio=data.chain.anio
            )


def plot_action_xt_chain(
    chain: PossessionChain,
    *,
    club_slug: str | None = None,
    rival_slug: str | None = None,
) -> ActionXTChainPlotResultDict:
    """Draw one possession chain. Attack to the right. Does not write a PNG."""
    from lpf.analytics.data.team_colors import team_palette

    slug = club_slug or "unknown"
    year = int(chain.anio) if str(chain.anio).isdigit() else None
    palette = team_palette(slug)
    pass_color = palette["primary"]
    shot_color = palette["secondary"] if palette["secondary"] != pass_color else "#e74c3c"

    # flip if chain owner is the away side in stored attack-right home frame
    flip = bool(chain.away_team_id and chain.team_id == chain.away_team_id)

    data = _ChainDraw(
        chain=chain,
        club_slug=club_slug,
        rival_slug=rival_slug,
        pass_color=pass_color,
        shot_color=shot_color,
        flip=flip,
        year=year,
    )
    figure = (
        PitchCard(ChainPitchLayout())
        .title(ChainTitle(data))
        .content(ChainMarks(data))
        .foot(ChainFoot(data))
        .panel(ChainMetrics(data))
        .figure()
    )

    return {
        "figure": figure,
        "chain_id": chain.chain_id,
        "danger_published": format_published(chain.danger),
        "n_actions": len(chain.actions),
    }


def plot_action_xt_chain_rank(
    model: ActionThreatModel,
    *,
    rank: int = 1,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    n: int = 10,
    goal_end: bool | None = None,
) -> ActionXTChainPlotResultDict:
    """Load one ranked chain and plot it."""
    chain = get_chain_by_rank(
        model,
        rank=rank,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        n=n,
        goal_end=goal_end,
    )
    return plot_action_xt_chain(chain, club_slug=equipo, rival_slug=rival)


def plot_action_xt_chain_ranks(
    model: ActionThreatModel,
    *,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    n: int = 10,
    rank: int | None = None,
    goal_end: bool | None = None,
) -> ActionXTChainPlotsResultDict:
    """Plot one ranked chain, or all matching chains when ``rank`` is omitted."""
    if rank is not None:
        plot = plot_action_xt_chain_rank(
            model,
            rank=rank,
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
            n=n,
            goal_end=goal_end,
        )
        return {"n_returned": 1, "plots": [plot]}

    chains = list_ranked_chains(
        model,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        n=n,
        goal_end=goal_end,
    )
    if not chains:
        raise ValueError("no chains match the selectors")
    plots = [
        plot_action_xt_chain(chain, club_slug=equipo, rival_slug=rival)
        for chain in chains
    ]
    return {"n_returned": len(plots), "plots": plots}


def _bars_fixture_line(
    *,
    anio: int,
    torneo: str,
    equipo: str,
    rival: str,
    fecha: str | None,
) -> str:
    """``Club – Rival  fecha N`` for the match header."""
    from lpf.analytics.data.loader import DataLoader

    meta = DataLoader.get_instance().resolve_fixture(
        anio=str(anio),
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
    )
    return format_fixture_line(
        _club_display(equipo, year=anio),
        _club_display(rival, year=anio),
        jornada_label(meta.jornada),
    )


def _bars_header(
    *,
    anio: int | None,
    torneo: str,
    equipo: str | None,
    rival: str | None,
    fecha: str | None,
    match: bool,
) -> BarHeader:
    from lpf.analytics.viz.hbar import season_header

    if match:
        assert equipo is not None and rival is not None and anio is not None
        return BarHeader(
            title=_club_display(equipo, year=anio),
            subtitle=league_line(anio),
            detail=_bars_fixture_line(
                anio=anio,
                torneo=torneo,
                equipo=equipo,
                rival=rival,
                fecha=fecha,
            ),
            crest_slug=equipo,
            crest_year=anio,
        )
    return season_header(anio=anio, torneo=torneo)


def plot_action_xt_bars(
    model: ActionThreatModel,
    *,
    anio: int | None = None,
    torneo: str | None = None,
    equipo: str | None = None,
    rival: str | None = None,
    fecha: str | None = None,
    jugador: str | None = None,
) -> ActionXTBarsResultDict:
    """Draw action-threat player bars. Does not refit or write a PNG."""
    from lpf.analytics.analysis.action_xt_rating import analyze_action_xt_rating

    table = analyze_action_xt_rating(
        model,
        anio=anio,
        torneo=torneo,
        equipo=equipo,
        rival=rival,
        fecha=fecha,
        jugador=jugador,
    )
    rows = table["rows"]
    assert torneo is not None
    match = table["scope"] == "match"
    xlabel = (
        "Amenaza por 90, ajustada por posesión"
        if table["scope"] == "tournament"
        else "Amenaza sumada en el partido"
    )
    footer = f"{table['n_players']} jugadores"
    figure = draw_ranked_bars(
        rows,
        values=[row["rating"] for row in rows],
        names=[row["jugador_name"] for row in rows],
        published=[row["rating_published"] for row in rows],
        xlabel=xlabel,
        footer=footer,
        header=_bars_header(
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
            match=match,
        ),
        bar_color=club_bar_color(equipo if match else None),
        label_gid="action-xt-bar",
    )
    return {
        "figure": figure,
        "torneo": torneo,
        "n_players": table["n_players"],
        "footer": footer,
        "labels": [row["rating_published"] for row in rows],
    }
