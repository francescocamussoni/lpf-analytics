"""Club passing-network visualisation. Imported lazily via ``lpf.analytics``."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from matplotlib.figure import Figure

from lpf.analytics.analysis.pass_network import NetworkAnalyzer, centralisation_index
from lpf.analytics.analysis.passes import PassAnalyzer
from lpf.analytics.data.loader import DataLoader, data_root_error
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.naming import display_name_from_slug
from lpf.analytics.types import PassNetworkResultDict
from lpf.analytics.viz.crests import draw_crest
from lpf.analytics.viz.pass_map import _draw_attack_direction
from lpf.analytics.viz.shot_map import (
    _club_venue,
    _cobertura_incompleta,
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
    FONT_FAMILY,
    FOOTER_SIZE,
    LEGEND_SIZE,
    NETWORK_EDGE_LW_MAX,
    NETWORK_EDGE_LW_MIN,
    NETWORK_NODE_SIZE_MAX,
    NETWORK_NODE_SIZE_MIN,
    SIDELINE_SIZE,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    format_fixture_line,
    format_network_passes_line,
)
from lpf.core.coverage import CoverageSummary


@dataclass
class PassEdge:
    passer_id: str
    recipient_id: str
    weight: int
    legs: list[tuple[str, tuple[float, float], str, tuple[float, float]]] = field(
        default_factory=list
    )
    drawn: bool = False
    linewidth: float = NETWORK_EDGE_LW_MIN


@dataclass
class PassNode:
    player_id: str
    name: str
    x_plot: float
    y_plot: float
    volume: int
    given: int
    size: float


@dataclass
class _BuiltNetwork:
    edges: list[PassEdge]
    nodes: list[PassNode]
    sin_ubicacion: int
    umbral: int
    venue: str
    club_slug: str
    home_slug: str
    away_slug: str
    equipo: str
    rival: str
    fecha: str
    torneo: str
    coverage: CoverageSummary
    cobertura_incompleta: bool


class PassNetwork:
    """One match, one club's starting-XI passing network."""

    def club(
        self,
        *,
        torneo: str,
        equipo: str,
        rival: str,
        fecha: str,
        umbral: int = 1,
    ) -> PassNetworkResultDict:
        """Draw the club's passing network for one fixture. Does not write files.

        Scope is one fixture via ``torneo``/``equipo``/``rival``/``fecha``.
        ``umbral`` is an integer ≥ 1 (not a match selector). There is no
        ``partido`` or ``jugador`` parameter.
        """
        built = self._build(
            torneo=torneo,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
            umbral=umbral,
        )
        drawn = [edge for edge in built.edges if edge.drawn]
        index = centralisation_index([node.given for node in built.nodes])
        return PassNetworkResultDict(
            figure=self._render(built),
            scope="club-match",
            umbral=built.umbral,
            total_passes=sum(edge.weight for edge in drawn),
            n_edges=len(drawn),
            n_nodes=len(built.nodes),
            centralisation_index=index,
            sin_ubicacion=built.sin_ubicacion,
            coverage=built.coverage,
            cobertura_incompleta=built.cobertura_incompleta,
        )

    def _build(
        self,
        *,
        torneo: str,
        equipo: str,
        rival: str,
        fecha: str,
        umbral: int,
    ) -> _BuiltNetwork:
        threshold = _require_umbral(umbral)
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
        xi = _starting_xi(events, club_id, equipo)
        coverage = _summary_from_meta(meta.coverage)
        edges, sin_ubicacion = _aggregate_edges(
            events,
            club_id=club_id,
            xi=xi,
            venue=club_venue,
            umbral=threshold,
        )
        nodes = _aggregate_nodes(edges, fecha)
        return _BuiltNetwork(
            edges=edges,
            nodes=nodes,
            sin_ubicacion=sin_ubicacion,
            umbral=threshold,
            venue=club_venue,
            club_slug=club_slug,
            home_slug=home_slug,
            away_slug=away_slug,
            equipo=equipo,
            rival=rival,
            fecha=fecha,
            torneo=torneo,
            coverage=coverage,
            cobertura_incompleta=_cobertura_incompleta(coverage),
        )

    def _render(self, built: _BuiltNetwork) -> Figure:
        return _draw_network(built)


def _require_umbral(umbral: object) -> int:
    if isinstance(umbral, bool) or not isinstance(umbral, int) or umbral < 1:
        raise ValueError(f"umbral inválido '{umbral}'; use un entero ≥ 1")
    return umbral


def _starting_xi(
    events: list[CanonicalEvent],
    club_id: str,
    equipo: str,
) -> tuple[str, ...]:
    setups = [
        event
        for event in events
        if event.type_name == "team_setup" and event.team_id == club_id
    ]
    if len(setups) != 1:
        raise ValueError(
            f"No se pudo resolver el once inicial de '{equipo}' "
            "(se espera un team_setup con 11 ids únicos)"
        )
    ids = setups[0].involved_player_ids
    if len(ids) != 11 or len(set(ids)) != 11:
        raise ValueError(
            f"No se pudo resolver el once inicial de '{equipo}' "
            "(se espera un team_setup con 11 ids únicos)"
        )
    return ids


def _plot_xy(
    x: float,
    y: float,
    *,
    venue: str,
) -> tuple[float, float]:
    return plot_x(x, venue=venue), plot_y(y, venue=venue)


def _aggregate_edges(
    events: list[CanonicalEvent],
    *,
    club_id: str,
    xi: tuple[str, ...],
    venue: str,
    umbral: int,
) -> tuple[list[PassEdge], int]:
    xi_set = set(xi)
    sorted_events = sorted(events, key=lambda event: event.seq)
    buckets: dict[tuple[str, str], PassEdge] = {}
    sin_ubicacion = 0
    for index, event in enumerate(sorted_events):
        if event.type_name != "pass" or event.team_id != club_id:
            continue
        if not PassAnalyzer._is_completed(event):
            continue
        if event.from_set_piece:
            continue
        passer_id = event.player_id
        if not passer_id or passer_id not in xi_set:
            continue
        recipient_id = NetworkAnalyzer._infer_recipient(
            sorted_events, index, club_id
        )
        if (
            recipient_id is None
            or recipient_id not in xi_set
            or recipient_id == passer_id
        ):
            continue
        located = (
            event.located
            and event.end_x is not None
            and event.end_y is not None
        )
        if not located:
            sin_ubicacion += 1
            continue
        left, right = sorted((passer_id, recipient_id))
        key = (left, right)
        edge = buckets.get(key)
        if edge is None:
            edge = PassEdge(passer_id=left, recipient_id=right, weight=0)
            buckets[key] = edge
        origin = _plot_xy(event.x, event.y, venue=venue)
        destination = _plot_xy(event.end_x, event.end_y, venue=venue)
        edge.weight += 1
        edge.legs.append((passer_id, origin, recipient_id, destination))

    edges = list(buckets.values())
    drawn_weights = [edge.weight for edge in edges if edge.weight >= umbral]
    for edge in edges:
        edge.drawn = edge.weight >= umbral
        if edge.drawn:
            edge.linewidth = _scale(
                edge.weight,
                drawn_weights,
                NETWORK_EDGE_LW_MIN,
                NETWORK_EDGE_LW_MAX,
            )
    return edges, sin_ubicacion


def _aggregate_nodes(edges: list[PassEdge], fecha: str) -> list[PassNode]:
    from lpf.analytics.data.player_registry import PlayerRegistry

    year = int(fecha[:4]) if len(fecha) >= 4 and fecha[:4].isdigit() else None
    registry = PlayerRegistry.get_instance()
    points: dict[str, list[tuple[float, float]]] = defaultdict(list)
    given: dict[str, int] = defaultdict(int)
    received: dict[str, int] = defaultdict(int)
    for edge in edges:
        if not edge.drawn:
            continue
        for passer_id, origin, recipient_id, destination in edge.legs:
            given[passer_id] += 1
            received[recipient_id] += 1
            points[passer_id].append(origin)
            points[recipient_id].append(destination)

    volumes = {
        player_id: given[player_id] + received[player_id]
        for player_id in points
    }
    volume_values = list(volumes.values())
    nodes: list[PassNode] = []
    for player_id, coords in points.items():
        xs = [x for x, _y in coords]
        ys = [_y for _x, _y in coords]
        volume = volumes[player_id]
        try:
            name = registry.get_name(player_id, year=year)
        except FileNotFoundError:
            name = registry.get_name(player_id, year=None)
        nodes.append(
            PassNode(
                player_id=player_id,
                name=name,
                x_plot=sum(xs) / len(xs),
                y_plot=sum(ys) / len(ys),
                volume=volume,
                given=given[player_id],
                size=_scale(
                    volume,
                    volume_values,
                    NETWORK_NODE_SIZE_MIN,
                    NETWORK_NODE_SIZE_MAX,
                ),
            )
        )
    return nodes


def _scale(
    value: int,
    values: list[int],
    minimum: float,
    maximum: float,
) -> float:
    if not values:
        return minimum
    lo = min(values)
    hi = max(values)
    if hi <= lo:
        return minimum
    t = (value - lo) / (hi - lo)
    return minimum + t * (maximum - minimum)


def _draw_network(built: _BuiltNetwork) -> Figure:
    color_primary = team_color(built.equipo, "primary")
    color_secondary = team_color(built.equipo, "secondary")
    fig, ax_head, ax_pitch, ax_foot, pitch = _new_shot_map_axes()
    drawn_edges = [edge for edge in built.edges if edge.drawn]
    nodes_by_id = {node.player_id: node for node in built.nodes}
    _draw_network_nodes(pitch, ax_pitch, built.nodes, color=color_primary)
    _draw_network_edges(pitch, ax_pitch, drawn_edges, nodes_by_id, color=color_primary)
    _label_network_nodes(ax_pitch, built.nodes, built.venue)
    _compose_sidelines(ax_pitch, built)
    _compose_header(ax_head, built)
    _compose_footer(ax_foot, built, drawn_edges)
    draw_crest(ax_head, slug=built.equipo, x=0.05, y=0.45, zoom=0.4)
    return fig


def _compose_header(ax_head: Any, built: _BuiltNetwork) -> None:
    ax_head.text(
        0.5,
        0.62,
        display_name_from_slug(built.equipo),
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
        _league_line(built.torneo),
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax_head.text(
        0.5,
        0.11,
        format_fixture_line(
            display_name_from_slug(built.equipo),
            display_name_from_slug(built.rival),
            built.fecha,
        ),
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    if built.cobertura_incompleta:
        _stamp_incomplete_coverage(ax_head)


def _compose_sidelines(ax_pitch: Any, built: _BuiltNetwork) -> None:
    home_name = display_name_from_slug(built.home_slug)
    away_name = display_name_from_slug(built.away_slug)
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


def _compose_footer(
    ax_foot: Any,
    built: _BuiltNetwork,
    drawn_edges: list[PassEdge],
) -> None:
    total_passes = sum(edge.weight for edge in drawn_edges)
    index = centralisation_index([node.given for node in built.nodes])
    _draw_attack_direction(ax_foot, attacks_left=built.venue == "home")
    ax_foot.text(
        0.5,
        0.67,
        format_network_passes_line(total_passes, index),
        ha="center",
        va="center",
        color="white",
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax_foot.text(
        0.5,
        0.48,
        f"{len(drawn_edges)} conexiones · {len(built.nodes)} jugadores",
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    _stamp_unlocated(ax_foot, built.sin_ubicacion)


def _draw_network_edges(
    pitch: Any,
    ax: Any,
    edges: list[PassEdge],
    nodes_by_id: dict[str, PassNode],
    *,
    color: str,
) -> None:
    for edge in edges:
        start = nodes_by_id[edge.passer_id]
        end = nodes_by_id[edge.recipient_id]
        pitch.lines(
            start.x_plot,
            start.y_plot,
            end.x_plot,
            end.y_plot,
            ax=ax,
            color=color,
            lw=edge.linewidth,
            capstyle="round",
            # headwidth=0,
            # headlength=0,
            zorder=3,
        )


def _draw_network_nodes(
    pitch: Any,
    ax: Any,
    nodes: list[PassNode],
    *,
    color: str,
) -> None:
    if not nodes:
        return
    pitch.scatter(
        [node.x_plot for node in nodes],
        [node.y_plot for node in nodes],
        ax=ax,
        s=[node.size for node in nodes],
        color=color,
        alpha=1.0,
        edgecolors="white",
        zorder=5,
        linewidths=1.5,
    )


def _label_network_nodes(ax: Any, nodes: list[PassNode], venue: str) -> None:
    for node in nodes:
        if venue == "away":
            x_plot = node.x_plot + 7.2
        else:
            x_plot = node.x_plot - 7.2
        ax.text(
            x_plot,
            node.y_plot + 7.2,
            node.name,
            ha="center",
            va="bottom",
            color="white",
            fontsize=LEGEND_SIZE,
            fontfamily=FONT_FAMILY,
            zorder=6,
        )
