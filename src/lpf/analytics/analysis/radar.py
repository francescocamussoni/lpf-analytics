"""Tournament team radar metrics (per-90)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xg import ModelXGStrategy, XGStrategy
from lpf.analytics.types import RadarStatsDict
from lpf.core.coverage import CoverageSummary

METRIC_NAMES: list[str] = [
    "shots",
    "shots_on_target",
    "goals",
    "xg_sum",
    "passes_completed",
    "pass_accuracy_pct",
    "tackles",
    "dribbles_completed",
]


class RadarAnalyzer(BaseAnalyzer):
    """Compute per-90 team metrics for a tournament."""

    def __init__(self, xg_strategy: XGStrategy | None = None) -> None:
        self._xg_strategy = xg_strategy

    def _resolved_xg(self) -> XGStrategy:
        if self._xg_strategy is None:
            from lpf.analytics.analysis.xg_model import fit_model
            from lpf.analytics.models.store import ensure_xg

            self._xg_strategy = ModelXGStrategy(ensure_xg(lambda: fit_model()[0]))
        return self._xg_strategy

    def run(  # type: ignore[override]
        self,
        team_events: dict[str, list[CanonicalEvent]],
        match_counts: dict[str, int],
        *,
        torneo: str,
        coverage: CoverageSummary,
        **kwargs: Any,
    ) -> AnalysisResult:
        del kwargs
        if not team_events:
            raise ValueError(f"No teams found for torneo '{torneo}'")

        metric_fns = self._metric_functions()
        per90_metrics: dict[str, dict[str, float]] = {}
        for team_slug, events in team_events.items():
            minutes = match_counts.get(team_slug, 0) * 90
            per90_metrics[team_slug] = self.compute_per90(events, metric_fns, minutes)

        return RadarStatsDict(
            metrics=per90_metrics,
            metric_names=METRIC_NAMES.copy(),
            torneo=torneo,
            coverage=coverage,
        )

    @staticmethod
    def compute_per90(
        events: list[CanonicalEvent],
        metric_fns: dict[str, Callable[[list[CanonicalEvent]], float]],
        minutes_played: float,
    ) -> dict[str, float]:
        factor = 90.0 / minutes_played if minutes_played > 0 else 0.0
        results: dict[str, float] = {}
        for name, metric_fn in metric_fns.items():
            raw_value = float(metric_fn(events))
            if name == "pass_accuracy_pct":
                results[name] = raw_value
            else:
                results[name] = raw_value * factor
        return results

    def _metric_functions(self) -> dict[str, Callable[[list[CanonicalEvent]], float]]:
        return {
            "shots": self._count_shots,
            "shots_on_target": self._count_shots_on_target,
            "goals": self._count_goals,
            "xg_sum": self._sum_xg,
            "passes_completed": self._count_passes_completed,
            "pass_accuracy_pct": self._pass_accuracy_pct,
            "tackles": self._count_tackles,
            "dribbles_completed": self._count_dribbles_completed,
        }

    @staticmethod
    def _is_shot(event: CanonicalEvent) -> bool:
        return event.type_name == "shot" and not event.own_goal

    @classmethod
    def _count_shots(cls, events: list[CanonicalEvent]) -> float:
        return float(sum(1 for event in events if cls._is_shot(event)))

    @classmethod
    def _count_shots_on_target(cls, events: list[CanonicalEvent]) -> float:
        return float(
            sum(1 for event in events if cls._is_shot(event) and event.on_target)
        )

    @staticmethod
    def _count_goals(events: list[CanonicalEvent]) -> float:
        return float(sum(1 for event in events if event.outcome == "goal"))

    def _sum_xg(self, events: list[CanonicalEvent]) -> float:
        shots = [event for event in events if self._is_shot(event)]
        return float(sum(self._resolved_xg().predict(shots)))

    @staticmethod
    def _is_pass_completed(event: CanonicalEvent) -> bool:
        if event.type_name != "pass":
            return False
        outcome = event.outcome
        if outcome is None:
            return True
        return outcome == "success"

    def _count_passes_completed(self, events: list[CanonicalEvent]) -> float:
        return float(sum(1 for event in events if self._is_pass_completed(event)))

    def _pass_accuracy_pct(self, events: list[CanonicalEvent]) -> float:
        passes = [event for event in events if event.type_name == "pass"]
        if not passes:
            return 0.0
        completed = sum(1 for event in passes if self._is_pass_completed(event))
        return 100.0 * completed / len(passes)

    @staticmethod
    def _count_tackles(events: list[CanonicalEvent]) -> float:
        return float(sum(1 for event in events if event.type_name == "tackle"))

    @staticmethod
    def _count_dribbles_completed(events: list[CanonicalEvent]) -> float:
        return float(
            sum(
                1
                for event in events
                if event.type_name == "take_on"
                and (event.outcome == "success" or event.outcome is None)
            )
        )
