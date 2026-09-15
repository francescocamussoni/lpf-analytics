"""Shot location analysis and statistics."""

from __future__ import annotations

from typing import Any

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xg import XGStrategy
from lpf.analytics.types import ShotStatsDict
from lpf.core.coverage import CoverageSummary


class ShotAnalyzer(BaseAnalyzer):
    """Select genuine attempts and compute shot statistics."""

    def run(  # type: ignore[override]
        self,
        events: list[CanonicalEvent],
        *,
        scope: str,
        xg_strategy: XGStrategy,
        coverage: CoverageSummary,
        jugador_id: str | None = None,
        jugador_name: str | None = None,
        **kwargs: Any,
    ) -> AnalysisResult:
        del kwargs
        shots = self._select_shots(events)
        xg_values = xg_strategy.predict(shots) if shots else []
        return self._compute_stats(
            shots,
            xg_values,
            scope,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
            coverage=coverage,
        )

    @staticmethod
    def _select_shots(events: list[CanonicalEvent]) -> list[CanonicalEvent]:
        """Return genuine attempts on goal, excluding own goals."""
        return [e for e in events if e.type_name == "shot" and not e.own_goal]

    def _compute_stats(
        self,
        shots: list[CanonicalEvent],
        xg_values: list[float],
        scope: str,
        *,
        coverage: CoverageSummary,
        jugador_id: str | None = None,
        jugador_name: str | None = None,
    ) -> ShotStatsDict:
        total = len(shots)
        on_target = sum(1 for shot in shots if shot.on_target)
        goals = sum(1 for shot in shots if shot.outcome == "goal")
        xg_sum = float(sum(xg_values))
        body_parts: dict[str, int] = {}
        for shot in shots:
            part = shot.body_part or "unknown"
            body_parts[part] = body_parts.get(part, 0) + 1

        return ShotStatsDict(
            total_shots=total,
            on_target=on_target,
            goals=goals,
            xg_sum=xg_sum,
            xg_per_shot=xg_sum / total if total else 0.0,
            shots_by_body_part=body_parts,
            scope=scope,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
            coverage=coverage,
        )


def shot_goal_count(events: list[CanonicalEvent]) -> int:
    """Goals among genuine attempts (own goals excluded)."""
    return sum(1 for shot in ShotAnalyzer._select_shots(events) if shot.outcome == "goal")
