"""Passing network analysis and visualisation."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import matplotlib.pyplot as plt
import networkx as nx

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.types import NetworkStatsDict
from lpf.analytics.viz.style import DEFAULT_STYLE, PitchStyle
from lpf.core.coverage import CoverageSummary

_BALL_OUT_TYPES = frozenset({"out"})


class NetworkAnalyzer(BaseAnalyzer):
    """
    Build and plot a directed passing network for one or more matches.

    Adaptation Notes
    ----------------
    Reference: ``Soccermatics/1_visualizing_data/3_passing_networks/plot_PassNetworks.ipynb``
    (StatsBomb data via ``Sbopen``). StatsBomb ``pass.recipient.id`` is not present in
    Opta F24; the recipient is inferred as the next non-ball-out event's
    ``player_id`` from the same team after each successful pass. Player node
    positions are the mean ``(x, y)`` of all events for that player in the
    aggregated sample.
    """

    def run(  # type: ignore[override]
        self,
        match_events: list[list[CanonicalEvent]],
        *,
        team_ids: list[str],
        equipo: str,
        title: str,
        registry: PlayerRegistry,
        years: list[int],
        matches_aggregated: int,
        coverage: CoverageSummary,
        style: PitchStyle | None = None,
        **kwargs: Any,
    ) -> AnalysisResult:
        """
        Build a passing network and return statistics.

        Parameters
        ----------
        match_events : list[list[CanonicalEvent]]
            Full chronological event lists, one per match.
        team_ids : list[str]
            Opta team IDs for ``equipo`` in each corresponding match.
        equipo : str
            Team slug (used in titles).
        title : str
            Figure title.
        registry : PlayerRegistry
            Player name resolver.
        years : list[int]
            Season years for player registry lookups.
        matches_aggregated : int
            Number of matches included in the network.
        coverage : CoverageSummary
            Aggregated delivery coverage for the listed matches.
        style : PitchStyle | None, optional
            Visual style configuration. Defaults to ``DEFAULT_STYLE``.
        **kwargs : Any
            Unused. Accepted for ``BaseAnalyzer`` interface compatibility.

        Returns
        -------
        fig : matplotlib.figure.Figure
            Pitch figure with network nodes and edges.
        stats : NetworkStatsDict
            Network statistics and centrality measures.

        """
        style = style or DEFAULT_STYLE
        for year in years:
            registry.load(year)

        graph = nx.DiGraph()
        position_sums: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])

        for events, team_id in zip(match_events, team_ids, strict=True):
            self._add_pass_edges(graph, events, team_id)
            self._accumulate_positions(position_sums, events, team_id)

        node_positions = self._mean_positions(position_sums)
        centrality = (
            nx.betweenness_centrality(graph, weight="weight") if graph.number_of_nodes() else {}
        )

        pitch = style.make_pitch()
        fig, ax = pitch.draw(figsize=(10, 7))

        if not graph.nodes:
            ax.text(
                60,
                40,
                "No data",
                ha="center",
                va="center",
                fontsize=14,
                color="white",
                fontfamily=style.font_family,
            )
        else:
            self._draw_edges(pitch, ax, graph, node_positions)
            self._draw_nodes(pitch, ax, graph, node_positions, registry, years)

        subtitle = f"{equipo} · {matches_aggregated} match(es)"
        style.apply_title(ax, title, subtitle=subtitle)
        style.add_datasource_label(fig, coverage=coverage)
        plt.tight_layout()

        stats = self._build_stats(
            graph, centrality, registry, years, matches_aggregated, coverage
        )
        return fig, stats

    @classmethod
    def _add_pass_edges(
        cls,
        graph: nx.DiGraph,
        events: list[CanonicalEvent],
        team_id: str,
    ) -> None:
        sorted_events = sorted(events, key=lambda event: event.seq)
        for index, event in enumerate(sorted_events):
            if not cls._is_successful_pass(event, team_id):
                continue
            passer_id = event.player_id
            if not passer_id:
                continue
            recipient_id = cls._infer_recipient(sorted_events, index, team_id)
            if recipient_id is None:
                continue
            if graph.has_edge(passer_id, recipient_id):
                graph[passer_id][recipient_id]["weight"] += 1
            else:
                graph.add_edge(passer_id, recipient_id, weight=1)

    @staticmethod
    def _is_successful_pass(event: CanonicalEvent, team_id: str) -> bool:
        if event.type_name != "pass" or event.team_id != team_id:
            return False
        outcome = event.outcome
        if outcome is None:
            return True
        return outcome == "success"

    @staticmethod
    def _infer_recipient(
        events: list[CanonicalEvent],
        pass_index: int,
        team_id: str,
    ) -> str | None:
        for next_event in events[pass_index + 1 :]:
            if next_event.type_name in _BALL_OUT_TYPES:
                continue
            if next_event.team_id != team_id:
                break
            if next_event.player_id:
                return next_event.player_id
        return None

    @staticmethod
    def _accumulate_positions(
        sums: dict[str, list[float]],
        events: list[CanonicalEvent],
        team_id: str,
    ) -> None:
        for event in events:
            if event.team_id != team_id or not event.player_id:
                continue
            entry = sums[event.player_id]
            entry[0] += event.x
            entry[1] += event.y
            entry[2] += 1.0

    @staticmethod
    def _mean_positions(
        sums: dict[str, list[float]],
    ) -> dict[str, tuple[float, float]]:
        positions: dict[str, tuple[float, float]] = {}
        for player_id, (x_sum, y_sum, count) in sums.items():
            if count > 0:
                positions[player_id] = (x_sum / count, y_sum / count)
        return positions

    @staticmethod
    def _draw_edges(
        pitch,
        ax,
        graph: nx.DiGraph,
        positions: dict[str, tuple[float, float]],
    ) -> None:
        weights = [data["weight"] for _, _, data in graph.edges(data=True)]
        max_weight = max(weights) if weights else 1.0
        for source, target, data in graph.edges(data=True):
            if source not in positions or target not in positions:
                continue
            x1, y1 = positions[source]
            x2, y2 = positions[target]
            line_width = 1.0 + 9.0 * data["weight"] / max_weight
            pitch.lines(
                x1,
                y1,
                x2,
                y2,
                ax=ax,
                color="#c7d5cc",
                alpha=0.7,
                linewidth=line_width,
                zorder=2,
            )

    @staticmethod
    def _draw_nodes(
        pitch,
        ax,
        graph: nx.DiGraph,
        positions: dict[str, tuple[float, float]],
        registry: PlayerRegistry,
        years: list[int],
    ) -> None:
        player_ids = [node for node in graph.nodes if node in positions]
        if not player_ids:
            return

        xs = [positions[player_id][0] for player_id in player_ids]
        ys = [positions[player_id][1] for player_id in player_ids]
        degrees = [graph.degree(player_id) for player_id in player_ids]
        max_degree = max(degrees) if degrees else 1
        sizes = [300.0 + 1200.0 * degree / max_degree for degree in degrees]

        pitch.scatter(
            xs,
            ys,
            s=sizes,
            c="#e74c3c",
            edgecolors="#c7d5cc",
            linewidths=1.0,
            alpha=0.95,
            ax=ax,
            zorder=3,
        )

        for player_id in player_ids:
            label = registry.get_name(player_id, year=years[0])
            x, y = positions[player_id]
            ax.text(
                x,
                y,
                label,
                ha="center",
                va="center",
                fontsize=8,
                color="white",
                fontweight="bold",
                zorder=4,
            )

    def _build_stats(
        self,
        graph: nx.DiGraph,
        centrality: dict[str, float],
        registry: PlayerRegistry,
        years: list[int],
        matches_aggregated: int,
        coverage: CoverageSummary,
    ) -> NetworkStatsDict:
        def player_name(player_id: str) -> str:
            return registry.get_name(player_id, year=years[0])

        nodes = sorted(player_name(player_id) for player_id in graph.nodes)
        top_connections = sorted(
            [
                (player_name(source), player_name(target), int(data["weight"]))
                for source, target, data in graph.edges(data=True)
            ],
            key=lambda item: item[2],
            reverse=True,
        )[:5]
        betweenness = {
            player_name(player_id): float(score)
            for player_id, score in centrality.items()
        }

        return NetworkStatsDict(
            nodes=nodes,
            top_connections=top_connections,
            betweenness_centrality=betweenness,
            matches_aggregated=matches_aggregated,
            coverage=coverage,
        )
