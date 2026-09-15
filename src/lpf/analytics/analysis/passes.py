"""Pass analysis and statistics."""

from __future__ import annotations

import math
from typing import Any

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.types import PassStatsDict
from lpf.core.coverage import CoverageSummary

_GOAL_X = 120.0
_GOAL_Y = 40.0
_PROGRESSIVE_THRESHOLD_YARDS = 10.0


class PassAnalyzer(BaseAnalyzer):
    """Compute pass statistics for a single match."""

    def run(  # type: ignore[override]
        self,
        events: list[CanonicalEvent],
        *,
        coverage: CoverageSummary,
        jugador_id: str | None = None,
        jugador_name: str | None = None,
        **kwargs: Any,
    ) -> AnalysisResult:
        del kwargs
        passes = [e for e in events if e.type_name == "pass"]
        return self._compute_stats(
            passes,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
            coverage=coverage,
        )

    def _compute_stats(
        self,
        passes: list[CanonicalEvent],
        *,
        coverage: CoverageSummary,
        jugador_id: str | None = None,
        jugador_name: str | None = None,
    ) -> PassStatsDict:
        total = len(passes)
        completed = sum(1 for p in passes if self._is_completed(p))
        lengths: list[float] = [
            length
            for p in passes
            if self._is_completed(p) and (length := self._pass_length(p)) is not None
        ]
        progressive = sum(1 for p in passes if self._is_progressive(p))

        return PassStatsDict(
            total_passes=total,
            completed=completed,
            completion_rate=completed / total if total else 0.0,
            avg_length_yards=sum(lengths) / len(lengths) if lengths else 0.0,
            progressive_passes=progressive,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
            coverage=coverage,
        )

    @staticmethod
    def _is_completed(pass_event: CanonicalEvent) -> bool:
        outcome = pass_event.outcome
        if outcome is None:
            return True
        return outcome == "success"

    @classmethod
    def is_drawable_pass(cls, event: CanonicalEvent) -> bool:
        """Open-play pass with origin and destination on the pitch.

        Set-piece restarts are excluded. Stats totals in ``run`` still count
        every ``type_name == "pass"`` event, including those restarts.
        """
        if event.type_name != "pass":
            return False
        if event.from_set_piece:
            return False
        if not event.located:
            return False
        if event.end_x is None or event.end_y is None:
            return False
        return True

    @staticmethod
    def _pass_length(pass_event: CanonicalEvent) -> float | None:
        if pass_event.end_x is None or pass_event.end_y is None:
            return None
        return math.hypot(
            pass_event.end_x - pass_event.x,
            pass_event.end_y - pass_event.y,
        )

    @classmethod
    def _is_progressive(cls, pass_event: CanonicalEvent) -> bool:
        if pass_event.end_x is None or pass_event.end_y is None:
            return False
        if not cls._is_completed(pass_event):
            return False
        start_dist = math.hypot(_GOAL_X - pass_event.x, _GOAL_Y - pass_event.y)
        end_dist = math.hypot(
            _GOAL_X - pass_event.end_x,
            _GOAL_Y - pass_event.end_y,
        )
        return (start_dist - end_dist) >= _PROGRESSIVE_THRESHOLD_YARDS
