"""Passing network statistics."""

from __future__ import annotations

from typing import Any

import networkx as nx

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.data.player_registry import PlayerRegistry
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.types import NetworkStatsDict
from lpf.core.coverage import CoverageSummary

_BALL_OUT_TYPES = frozenset({"out"})


def centralisation_index(pass_counts: list[int]) -> float:
    """Freeman-style pass-volume centralisation in ``[0, 1]``.

    ``sum(max − p_i) / ((n − 1) * sum(p_i))``. One passer and ``n − 1``
    silent teammates → ``1``. Equal volumes → ``0``. Empty or a single
    player → ``0``.
    """
    n = len(pass_counts)
    total = sum(pass_counts)
    if n < 2 or total <= 0:
        return 0.0
    peak = max(pass_counts)
    return sum(peak - count for count in pass_counts) / ((n - 1) * total)


class NetworkAnalyzer(BaseAnalyzer):
    """Build a directed passing network and return centrality statistics."""

    def run(  # type: ignore[override]
        self,
        match_events: list[list[CanonicalEvent]],
        *,
        team_ids: list[str],
        registry: PlayerRegistry,
        years: list[int],
        matches_aggregated: int,
        coverage: CoverageSummary,
        **kwargs: Any,
    ) -> AnalysisResult:
        del kwargs
        for year in years:
            registry.load(year)

        graph = nx.DiGraph()
        for events, team_id in zip(match_events, team_ids, strict=True):
            self._add_pass_edges(graph, events, team_id)

        centrality = (
            nx.betweenness_centrality(graph, weight="weight") if graph.number_of_nodes() else {}
        )
        return self._build_stats(
            graph, centrality, registry, years, matches_aggregated, coverage
        )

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
        given = [int(weight) for _, weight in graph.out_degree(weight="weight")]

        return NetworkStatsDict(
            nodes=nodes,
            top_connections=top_connections,
            betweenness_centrality=betweenness,
            centralisation_index=centralisation_index(given),
            matches_aggregated=matches_aggregated,
            coverage=coverage,
        )
