"""Club passing-network visualisation. Imported lazily via ``lpf.analytics``."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from matplotlib.figure import Figure

from lpf.analytics.analysis.pass_network import NetworkAnalyzer, centralisation_index
from lpf.analytics.analysis.passes import PassAnalyzer
from lpf.analytics.data.loader import DataLoader, MatchMeta
from lpf.analytics.data.team_colors import team_color
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.naming import display_name_from_slug
from lpf.analytics.types import PassNetworkResultDict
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
    NETWORK_EDGE_LW_MAX,
    NETWORK_EDGE_LW_MIN,
    NETWORK_NODE_SIZE_MAX,
    NETWORK_NODE_SIZE_MIN,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    format_fixture_line,
    format_network_passes_line,
    jornada_label,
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
    anio: str
    torneo: str
    coverage: CoverageSummary
    cobertura_incompleta: bool


class PassNetwork:
    """One match, one club's starting-XI passing network."""

    def club(
        self,
        *,
        meta: MatchMeta,
        equipo: str,
        umbral: int = 1,
    ) -> PassNetworkResultDict:
        """Draw the club's passing network for one fixture. Does not write files.

        ``umbral`` is an integer ≥ 1 (not a match selector). There is no
        ``partido`` or ``jugador`` parameter.
        """
        built = self._build(meta=meta, equipo=equipo, umbral=umbral)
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
        meta: MatchMeta,
        equipo: str,
        umbral: int,
    ) -> _BuiltNetwork:
        threshold = _require_umbral(umbral)
        loader = DataLoader.get_instance()
        rival = meta.opponent_of(equipo)
        torneo = meta.torneo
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
        xi = _starting_xi(events, club_id, equipo)
        coverage = summary_from_meta(meta.coverage)
        edges, sin_ubicacion = _aggregate_edges(
            events,
            club_id=club_id,
            xi=xi,
            venue=venue,
            umbral=threshold,
        )
        nodes = _aggregate_nodes(edges, meta.anio)
        return _BuiltNetwork(
            edges=edges,
            nodes=nodes,
            sin_ubicacion=sin_ubicacion,
            umbral=threshold,
            venue=venue,
            club_slug=club_slug,
            home_slug=home_slug,
            away_slug=away_slug,
            equipo=equipo,
            rival=rival,
            fecha=jornada_label(meta.jornada),
            anio=meta.anio,
            torneo=torneo,
            coverage=coverage,
            cobertura_incompleta=cobertura_incompleta(coverage),
        )

    def _render(self, built: _BuiltNetwork) -> Figure:
        home_name = display_name_from_slug(built.home_slug)
        away_name = display_name_from_slug(built.away_slug)
        return (
            PitchCard(StandardPitchLayout())
            .side_left(Sideline(away_name))
            .side_right(Sideline(home_name))
            .title(PassNetworkTitle(built))
            .content(PassNetworkMarks(built))
            .foot(PassNetworkFoot(built))
            .figure()
        )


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


def _aggregate_nodes(edges: list[PassEdge], anio: str) -> list[PassNode]:
    from lpf.analytics.data.player_registry import PlayerRegistry

    year = int(anio) if len(anio) >= 4 and anio[:4].isdigit() else None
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


class PassNetworkTitle:
    def __init__(self, built: _BuiltNetwork) -> None:
        self.built = built

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        built = self.built
        ax.text(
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
        ax.text(
            0.5,
            0.33,
            league_line(built.anio),
            ha="center",
            va="center",
            color="#c7d5cc",
            fontsize=SUBTITLE_SIZE,
            fontfamily=FONT_FAMILY,
        )
        ax.text(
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
            stamp_incomplete_coverage(ax)
        draw_crest(ax, slug=built.equipo, x=0.05, y=0.45, zoom=0.4, anio=built.anio)


class PassNetworkMarks:
    def __init__(self, built: _BuiltNetwork) -> None:
        self.built = built

    def render(self, target: ZoneTarget) -> None:
        built = self.built
        color_primary = team_color(built.equipo, "primary")
        drawn_edges = [edge for edge in built.edges if edge.drawn]
        nodes_by_id = {node.player_id: node for node in built.nodes}
        _draw_network_nodes(target.pitch, target.ax, built.nodes, color=color_primary)
        _draw_network_edges(
            target.pitch, target.ax, drawn_edges, nodes_by_id, color=color_primary
        )
        _label_network_nodes(target.ax, built.nodes, built.venue)


class PassNetworkFoot:
    def __init__(self, built: _BuiltNetwork) -> None:
        self.built = built

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        built = self.built
        drawn_edges = [edge for edge in built.edges if edge.drawn]
        total_passes = sum(edge.weight for edge in drawn_edges)
        index = centralisation_index([node.given for node in built.nodes])
        attack_direction(ax, attacks_left=built.venue == "home")
        ax.text(
            0.5,
            0.67,
            format_network_passes_line(total_passes, index),
            ha="center",
            va="center",
            color="white",
            fontsize=FOOTER_SIZE,
            fontfamily=FONT_FAMILY,
        )
        ax.text(
            0.5,
            0.48,
            f"{len(drawn_edges)} conexiones · {len(built.nodes)} jugadores",
            ha="center",
            va="center",
            color="#c7d5cc",
            fontsize=SUBTITLE_SIZE,
            fontfamily=FONT_FAMILY,
        )
        stamp_unlocated(ax, built.sin_ubicacion)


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
    GAP = 3.2
    for node in nodes:
        if venue == "away":
            x_plot = node.x_plot + GAP
        else:
            x_plot = node.x_plot - GAP
        ax.text(
            x_plot,
            node.y_plot + GAP,
            node.name,
            ha="center",
            va="bottom",
            color="white",
            fontsize=LEGEND_SIZE,
            fontfamily=FONT_FAMILY,
            zorder=6,
        )
