"""Club pass-origin heatmap. Imported lazily via ``lpf.analytics``."""

from __future__ import annotations

from collections import Counter
from typing import Any, Literal

from matplotlib.figure import Figure

from lpf.analytics.analysis.danger_passes import danger_pass_origins
from lpf.analytics.analysis.heatmap_passes import is_heatmap_origin
from lpf.analytics.data.loader import DataLoader, data_root_error
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.analytics.naming import display_name_from_slug
from lpf.analytics.types import PassHeatmapResultDict
from lpf.analytics.viz.crests import draw_crest
from lpf.analytics.viz.pass_map import _draw_attack_direction
from lpf.analytics.viz.shot_map import (
    _club_venue,
    _cobertura_incompleta,
    _league_line,
    _stamp_incomplete_coverage,
    _stamp_unlocated,
    _summary_from_meta,
    plot_x,
    plot_y,
)
from lpf.analytics.viz.style import (
    FONT_FAMILY,
    FOOTER_SIZE,
    HEATMAP_BINS_X,
    HEATMAP_BINS_Y,
    HEATMAP_TOP_PLAYERS,
    LEGEND_SIZE,
    SIDELINE_SIZE,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    format_fixture_line,
    format_heatmap_grid,
    format_matches_aggregated,
    format_passes_total,
    heatmap_club_cmap,
    jornada_label,
)
from lpf.core.coverage import CoverageSummary, aggregate_coverage

HeatmapKind = Literal["passes", "danger_passes"]
HeatmapPoint = Literal["salida", "recepcion"]

_KIND_PASSES: HeatmapKind = "passes"
_KIND_DANGER: HeatmapKind = "danger_passes"
_POINT_SALIDA: HeatmapPoint = "salida"
_POINT_RECEPCION: HeatmapPoint = "recepcion"
_DANGER_HEADING = "Pases de peligro"
_POINT_LABEL = {_POINT_SALIDA: "Salida", _POINT_RECEPCION: "Recepción"}


def _require_bins(bins_x: object, bins_y: object) -> tuple[int, int]:
    values = (("bins_x", bins_x), ("bins_y", bins_y))
    parsed: list[int] = []
    for name, value in values:
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be an integer >= 1, got {value!r}")
        parsed.append(value)
    return parsed[0], parsed[1]


def _require_scope(rival: str | None, fecha: str | None) -> str:
    if rival is None and fecha is not None:
        raise ValueError("fecha solo acota el cruce; indicá rival")
    if rival is not None:
        return "club-match"
    return "club-tournament"


def _sin_ubicacion(events: list[CanonicalEvent], club_id: str) -> int:
    count = 0
    for event in events:
        if event.type_name != "pass" or event.team_id != club_id:
            continue
        if event.from_set_piece:
            continue
        if not event.located:
            count += 1
    return count


def _general_origins(
    events: list[CanonicalEvent], club_id: str
) -> list[CanonicalEvent]:
    return [event for event in events if is_heatmap_origin(event, club_id)]


def _select_origins(
    events: list[CanonicalEvent],
    club_id: str,
    *,
    kind: HeatmapKind,
) -> list[CanonicalEvent]:
    if kind == _KIND_DANGER:
        return danger_pass_origins(events, club_id)
    return _general_origins(events, club_id)


def _player_bar_label(player_id: str, year: int | None) -> str:
    from lpf.analytics.data.player_registry import PlayerRegistry

    registry = PlayerRegistry.get_instance()
    if year is not None:
        try:
            info = registry.get_info(player_id, year)
        except FileNotFoundError:
            info = None
        if info is not None:
            label = (info.match_name or info.last_name or "").strip()
            if label:
                return label
    name = registry.get_name(player_id, year=None)
    token = name.strip().split()[-1] if name.strip() else player_id
    return token


def _rank_player_passes(
    origins: list[CanonicalEvent],
    *,
    year: int | None,
    limit: int = HEATMAP_TOP_PLAYERS,
) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    for event in origins:
        counts[event.player_id or "s/d"] += 1
    merged: Counter[str] = Counter()
    for player_id, volume in counts.items():
        label = "s/d" if player_id == "s/d" else _player_bar_label(player_id, year)
        merged[label] += volume
    ranked = sorted(merged.items(), key=lambda item: (-item[1], item[0]))
    return ranked[:limit]


def _require_punto(punto: object) -> HeatmapPoint:
    if punto not in {_POINT_SALIDA, _POINT_RECEPCION}:
        raise ValueError(f"punto must be 'salida' or 'recepcion', got {punto!r}")
    return punto  # type: ignore[return-value]


def _has_reception(event: CanonicalEvent) -> bool:
    return event.end_x is not None and event.end_y is not None


def _placed_events(
    events: list[CanonicalEvent], *, punto: HeatmapPoint
) -> list[CanonicalEvent]:
    if punto == _POINT_SALIDA:
        return events
    return [event for event in events if _has_reception(event)]


def _sin_destino(
    events: list[CanonicalEvent], club_id: str, *, kind: HeatmapKind
) -> int:
    selected = _select_origins(events, club_id, kind=kind)
    return sum(1 for event in selected if not _has_reception(event))


def _oriented_xy(
    event: CanonicalEvent, *, venue: str | None, punto: HeatmapPoint
) -> tuple[float, float]:
    if punto == _POINT_RECEPCION:
        x = float(event.end_x)  # type: ignore[arg-type]
        y = float(event.end_y)  # type: ignore[arg-type]
    else:
        x, y = event.x, event.y
    if venue is None:
        return x, y
    return plot_x(x, venue=venue), plot_y(y, venue=venue)


class PassHeatmap:
    """Club pass-origin heatmap for one fixture or one tournament."""

    def fixture(
        self,
        *,
        anio: int,
        torneo: str,
        equipo: str,
        rival: str,
        fecha: str | None = None,
        bins_x: int = HEATMAP_BINS_X,
        bins_y: int = HEATMAP_BINS_Y,
        kind: HeatmapKind = _KIND_PASSES,
        jugadores: bool = False,
        punto: HeatmapPoint = _POINT_SALIDA,
    ) -> PassHeatmapResultDict:
        """Draw one club's passes in one fixture. Does not write files."""
        return self.club(
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
            bins_x=bins_x,
            bins_y=bins_y,
            kind=kind,
            jugadores=jugadores,
            punto=punto,
        )

    def tournament(
        self,
        *,
        anio: int,
        torneo: str,
        equipo: str,
        bins_x: int = HEATMAP_BINS_X,
        bins_y: int = HEATMAP_BINS_Y,
        kind: HeatmapKind = _KIND_PASSES,
        jugadores: bool = False,
        punto: HeatmapPoint = _POINT_SALIDA,
    ) -> PassHeatmapResultDict:
        """Draw one club's passes across a tournament. Does not write files."""
        return self.club(
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            bins_x=bins_x,
            bins_y=bins_y,
            kind=kind,
            jugadores=jugadores,
            punto=punto,
        )

    def club(
        self,
        *,
        anio: int,
        torneo: str,
        equipo: str,
        rival: str | None = None,
        fecha: str | None = None,
        bins_x: int = HEATMAP_BINS_X,
        bins_y: int = HEATMAP_BINS_Y,
        kind: HeatmapKind = _KIND_PASSES,
        jugadores: bool = False,
        punto: HeatmapPoint = _POINT_SALIDA,
    ) -> PassHeatmapResultDict:
        """Cruce when ``rival`` is set; team scope when it is omitted."""
        bins_x, bins_y = _require_bins(bins_x, bins_y)
        punto = _require_punto(punto)
        if not isinstance(jugadores, bool):
            raise ValueError(f"jugadores must be True or False, got {jugadores!r}")
        if kind not in {_KIND_PASSES, _KIND_DANGER}:
            raise ValueError(f"kind must be 'passes' or 'danger_passes', got {kind!r}")
        scope = _require_scope(rival, fecha)
        loader = DataLoader.get_instance()
        if scope == "club-match":
            assert rival is not None
            return self._club_match(
                loader,
                anio=anio,
                torneo=torneo,
                equipo=equipo,
                rival=rival,
                fecha=fecha,
                bins_x=bins_x,
                bins_y=bins_y,
                kind=kind,
                jugadores=jugadores,
                punto=punto,
            )
        return self._club_tournament(
            loader,
            anio=anio,
            torneo=torneo,
            equipo=equipo,
            bins_x=bins_x,
            bins_y=bins_y,
            kind=kind,
            jugadores=jugadores,
            punto=punto,
        )

    def _club_match(
        self,
        loader: DataLoader,
        *,
        anio: int,
        torneo: str,
        equipo: str,
        rival: str,
        fecha: str | None,
        bins_x: int,
        bins_y: int,
        kind: HeatmapKind,
        jugadores: bool,
        punto: HeatmapPoint,
    ) -> PassHeatmapResultDict:
        meta = loader.resolve_fixture(
            anio=str(anio),
            torneo=torneo,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
        )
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
        origins = _placed_events(
            _select_origins(events, club_id, kind=kind), punto=punto
        )
        xs = [
            xy[0]
            for xy in (_oriented_xy(event, venue=club_venue, punto=punto) for event in origins)
        ]
        ys = [
            xy[1]
            for xy in (_oriented_xy(event, venue=club_venue, punto=punto) for event in origins)
        ]
        coverage = _summary_from_meta(meta.coverage)
        incomplete = _cobertura_incompleta(coverage)
        sin_ubicacion = (
            _sin_destino(events, club_id, kind=kind)
            if punto == _POINT_RECEPCION
            else _sin_ubicacion(events, club_id)
        )
        figure = _draw_heatmap(
            xs=xs,
            ys=ys,
            bins_x=bins_x,
            bins_y=bins_y,
            equipo=equipo,
            anio=anio,
            kind=kind,
            scope="club-match",
            matches_aggregated=1,
            sin_ubicacion=sin_ubicacion,
            cobertura_incompleta=incomplete,
            club_venue=club_venue,
            home_name=display_name_from_slug(home_slug),
            away_name=display_name_from_slug(away_slug),
            fixture_line=format_fixture_line(
                display_name_from_slug(equipo),
                display_name_from_slug(rival),
                jornada_label(meta.jornada),
            ),
            player_counts=(
                _rank_player_passes(origins, year=anio)
                if jugadores
                else []
            ),
            jugadores=jugadores,
            punto=punto,
        )
        return PassHeatmapResultDict(
            figure=figure,
            scope="club-match",
            kind=kind,
            bins_x=bins_x,
            bins_y=bins_y,
            total_passes=len(origins),
            matches_aggregated=1,
            sin_ubicacion=sin_ubicacion,
            coverage=coverage,
            cobertura_incompleta=incomplete,
        )

    def _club_tournament(
        self,
        loader: DataLoader,
        *,
        anio: int,
        torneo: str,
        equipo: str,
        bins_x: int,
        bins_y: int,
        kind: HeatmapKind,
        jugadores: bool,
        punto: HeatmapPoint,
    ) -> PassHeatmapResultDict:
        matches = loader.find_matches(anio=str(anio), torneo=torneo, team=equipo)
        if not matches:
            raise data_root_error(
                f"No events for equipo='{equipo}' torneo='{torneo}'"
            )
        xs: list[float] = []
        ys: list[float] = []
        all_origins: list[CanonicalEvent] = []
        sin_ubicacion = 0
        for meta in matches:
            events = loader.load_full_match_events(meta)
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
            origins = _placed_events(
                _select_origins(events, club_id, kind=kind), punto=punto
            )
            all_origins.extend(origins)
            for event in origins:
                x_plot, y_plot = _oriented_xy(event, venue=None, punto=punto)
                xs.append(x_plot)
                ys.append(y_plot)
            if punto == _POINT_RECEPCION:
                sin_ubicacion += _sin_destino(events, club_id, kind=kind)
            else:
                sin_ubicacion += _sin_ubicacion(events, club_id)
        coverage = aggregate_coverage([meta.coverage for meta in matches])
        incomplete = _cobertura_incompleta(coverage)
        figure = _draw_heatmap(
            xs=xs,
            ys=ys,
            bins_x=bins_x,
            bins_y=bins_y,
            equipo=equipo,
            anio=anio,
            kind=kind,
            scope="club-tournament",
            matches_aggregated=len(matches),
            sin_ubicacion=sin_ubicacion,
            cobertura_incompleta=incomplete,
            club_venue="away",
            home_name="",
            away_name="",
            fixture_line=None,
            player_counts=(
                _rank_player_passes(all_origins, year=anio)
                if jugadores
                else []
            ),
            jugadores=jugadores,
            punto=punto,
        )
        return PassHeatmapResultDict(
            figure=figure,
            scope="club-tournament",
            kind=kind,
            bins_x=bins_x,
            bins_y=bins_y,
            total_passes=len(xs),
            matches_aggregated=len(matches),
            sin_ubicacion=sin_ubicacion,
            coverage=coverage,
            cobertura_incompleta=incomplete,
        )


def _draw_heatmap(
    *,
    xs: list[float],
    ys: list[float],
    bins_x: int,
    bins_y: int,
    equipo: str,
    anio: int | str,
    kind: HeatmapKind,
    scope: str,
    matches_aggregated: int,
    sin_ubicacion: int,
    cobertura_incompleta: bool,
    club_venue: str,
    home_name: str,
    away_name: str,
    fixture_line: str | None,
    player_counts: list[tuple[str, int]],
    jugadores: bool,
    punto: HeatmapPoint,
) -> Figure:
    import numpy as np

    fig, ax_head, ax_pitch, ax_bars, ax_foot, pitch = _new_pass_heatmap_axes(
        jugadores=jugadores
    )
    cmap = heatmap_club_cmap(equipo)
    if xs:
        bin_stat = pitch.bin_statistic(
            xs,
            ys,
            statistic="count",
            bins=(bins_x, bins_y),
            normalize=False,
        )
    else:
        bin_stat = pitch.bin_statistic(
            np.array([]),
            np.array([]),
            statistic="count",
            bins=(bins_x, bins_y),
            normalize=False,
        )
    counts = np.asarray(bin_stat["statistic"], dtype=float)
    vmax = float(counts.max()) if counts.size and counts.max() > 0 else 1.0
    mesh = pitch.heatmap(
        bin_stat,
        ax=ax_pitch,
        cmap=cmap,
        vmin=0,
        vmax=vmax,
        edgecolors="#c7d5cc",
        linewidth=0.35,
        zorder=1,
        alpha=0.88,
    )
    mesh.set_zorder(1)

    if scope == "club-match":
        ax_pitch.text(
            -7.5,
            34,
            away_name,
            rotation=90,
            ha="center",
            va="center",
            color="white",
            fontsize=SIDELINE_SIZE,
            fontfamily=FONT_FAMILY,
            zorder=6,
            clip_on=True,
        )
        ax_pitch.text(
            112.5,
            34,
            home_name,
            rotation=270,
            ha="center",
            va="center",
            color="white",
            fontsize=SIDELINE_SIZE,
            fontfamily=FONT_FAMILY,
            zorder=6,
            clip_on=True,
        )

    title_y = 0.70 if kind == _KIND_DANGER else 0.62
    ax_head.text(
        0.5,
        title_y,
        display_name_from_slug(equipo),
        ha="center",
        va="center",
        color="white",
        fontsize=TITLE_SIZE,
        fontfamily=FONT_FAMILY,
        fontweight="bold",
    )
    subtitle = (
        f"{_DANGER_HEADING} · {_POINT_LABEL[punto]}"
        if kind == _KIND_DANGER
        else _POINT_LABEL[punto]
    )
    ax_head.text(
        0.5,
        0.48 if kind == _KIND_DANGER else 0.46,
        subtitle,
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax_head.text(
        0.5,
        0.33 if kind == _KIND_PASSES else 0.28,
        _league_line(anio),
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    if fixture_line is not None:
        ax_head.text(
            0.5,
            0.11,
            fixture_line,
            ha="center",
            va="center",
            color="#c7d5cc",
            fontsize=SUBTITLE_SIZE,
            fontfamily=FONT_FAMILY,
        )
    if cobertura_incompleta:
        _stamp_incomplete_coverage(ax_head)

    attacks_left = club_venue == "home"
    _draw_attack_direction(ax_foot, attacks_left=attacks_left)
    ax_foot.text(
        0.5,
        0.67,
        format_passes_total(len(xs)),
        ha="center",
        va="center",
        color="white",
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax_foot.text(
        0.5,
        0.50,
        format_heatmap_grid(bins_x, bins_y),
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    if scope == "club-tournament":
        ax_foot.text(
            0.5,
            0.40,
            format_matches_aggregated(matches_aggregated),
            ha="center",
            va="center",
            color="#c7d5cc",
            fontsize=FOOTER_SIZE,
            fontfamily=FONT_FAMILY,
        )
    if jugadores and ax_bars is not None:
        _draw_player_bars(ax_bars, player_counts, equipo=equipo)
    _draw_count_colorbar(ax_foot, mesh)
    _stamp_unlocated(ax_foot, sin_ubicacion)
    draw_crest(ax_head, slug=equipo, x=0.05, y=0.45, zoom=0.4, anio=anio)
    return fig


def _heatmap_pitch() -> Any:
    from mplsoccer import Pitch

    return Pitch(
        pitch_type="custom",
        pitch_length=PITCH_LENGTH,
        pitch_width=PITCH_WIDTH,
        pitch_color="#0e1117",
        line_color="#c7d5cc",
        linewidth=1.2,
        line_alpha=0.95,
        line_zorder=5,
        pad_top=0.5,
        pad_bottom=0.5,
        pad_left=18.0,
        pad_right=14.0,
        axis=False,
        label=False,
        tick=False,
        goal_type="box",
        spot_scale=0.004,
        stripe=False,
    )


def _new_pass_heatmap_axes(
    *, jugadores: bool
) -> tuple[Any, Any, Any, Any | None, Any, Any]:
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    if jugadores:
        fig = plt.figure(figsize=(13.8, 9.5), facecolor="#0e1117")
        grid = GridSpec(
            3,
            2,
            height_ratios=[0.2, 1.0, 0.36],
            width_ratios=[3.55, 1.0],
            hspace=0.06,
            wspace=0.06,
            figure=fig,
        )
        ax_head = fig.add_subplot(grid[0, 0])
        ax_pitch = fig.add_subplot(grid[1, 0])
        ax_bars = fig.add_subplot(grid[1, 1])
        ax_foot = fig.add_subplot(grid[2, 0])
        ax_bars.set_facecolor("#0e1117")
    else:
        fig = plt.figure(figsize=(10.5, 9.5), facecolor="#0e1117")
        grid = GridSpec(3, 1, height_ratios=[0.2, 1.0, 0.36], hspace=0.06, figure=fig)
        ax_head = fig.add_subplot(grid[0])
        ax_pitch = fig.add_subplot(grid[1])
        ax_bars = None
        ax_foot = fig.add_subplot(grid[2])

    for axes in (ax_head, ax_foot):
        axes.set_xlim(0, 1)
        axes.set_ylim(0, 1)
        axes.axis("off")
        axes.set_facecolor("#0e1117")
    pitch = _heatmap_pitch()
    pitch.draw(ax=ax_pitch)
    return fig, ax_head, ax_pitch, ax_bars, ax_foot, pitch


def _draw_player_bars(
    ax: Any,
    player_counts: list[tuple[str, int]],
    *,
    equipo: str,
) -> None:
    from matplotlib.ticker import MaxNLocator

    ax.tick_params(colors="#c7d5cc", labelsize=LEGEND_SIZE)
    ax.xaxis.label.set_color("#c7d5cc")
    ax.yaxis.label.set_color("#c7d5cc")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.spines["bottom"].set_visible(True)
    ax.spines["bottom"].set_color("#c7d5cc")
    ax.set_title(
        "Jugadores",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
        pad=6,
    )
    if not player_counts:
        ax.set_xticks([])
        ax.set_yticks([])
        return

    labels = [name for name, _ in reversed(player_counts)]
    values = [count for _, count in reversed(player_counts)]
    positions = list(range(len(labels)))
    ax.barh(
        positions,
        values,
        color=team_color(equipo, "primary"),
        height=0.72,
        edgecolor="#c7d5cc",
        linewidth=0.4,
        zorder=2,
    )
    ax.set_yticks(positions)
    ax.set_yticklabels(labels, fontfamily=FONT_FAMILY, fontsize=LEGEND_SIZE)
    ax.yaxis.tick_right()
    ax.set_xlabel(
        "pases",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax.xaxis.set_major_locator(MaxNLocator(nbins=4, integer=True, min_n_ticks=2))
    peak = max(values)
    ax.set_xlim(0, peak * 1.18 if peak else 1)
    ax.tick_params(axis="y", length=0, pad=8)
    for pos, value in zip(positions, values, strict=True):
        ax.text(
            value,
            pos,
            f"{value} ",
            va="center",
            ha="right",
            color="white",
            fontsize=SUBTITLE_SIZE,
            fontfamily=FONT_FAMILY,
            clip_on=True,
        )


def _draw_count_colorbar(ax_foot: Any, mesh: Any) -> None:
    """Horizontal scale under the footer totals: 0 → max origins per cell."""
    from matplotlib.ticker import FormatStrFormatter, MaxNLocator

    cax = ax_foot.inset_axes([0.22, 0.18, 0.56, 0.09])
    cax.set_facecolor("#0e1117")
    colorbar = ax_foot.figure.colorbar(mesh, cax=cax, orientation="horizontal")
    colorbar.ax.tick_params(
        colors="#c7d5cc",
        labelsize=SUBTITLE_SIZE,
        length=3,
        width=0.8,
    )
    colorbar.outline.set_edgecolor("#c7d5cc")
    colorbar.outline.set_linewidth(0.6)
    colorbar.locator = MaxNLocator(nbins=4, integer=True, min_n_ticks=2)
    colorbar.formatter = FormatStrFormatter("%d")
    colorbar.update_ticks()
    for label in colorbar.ax.get_xticklabels():
        label.set_fontfamily(FONT_FAMILY)
        label.set_color("#c7d5cc")
    colorbar.ax.set_xlabel(
        "por celda",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
        labelpad=1,
    )
