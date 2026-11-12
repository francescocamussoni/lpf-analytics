"""Pass-origin heat-map statistics (peak zone via KDE)."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.stats import gaussian_kde

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.analytics.types import HeatmapStatsDict
from lpf.core.coverage import CoverageSummary

_GRID_POINTS = 120


class HeatmapAnalyzer(BaseAnalyzer):
    """Compute pass-origin counts and the KDE peak zone."""

    def run(  # type: ignore[override]
        self,
        events: list[CanonicalEvent],
        *,
        scope: str,
        coverage: CoverageSummary,
        **kwargs: Any,
    ) -> AnalysisResult:
        del kwargs
        passes = [event for event in events if event.type_name == "pass"]
        peak_x, peak_y = self._default_peak()
        if len(passes) == 1:
            peak_x, peak_y = passes[0].x, passes[0].y
        elif len(passes) > 1:
            xs = np.array([event.x for event in passes], dtype=float)
            ys = np.array([event.y for event in passes], dtype=float)
            peak_x, peak_y = self._peak_from_kde(xs, ys)

        return HeatmapStatsDict(
            total_passes=len(passes),
            peak_zone_x=float(peak_x),
            peak_zone_y=float(peak_y),
            scope=scope,
            coverage=coverage,
        )

    @staticmethod
    def _default_peak() -> tuple[float, float]:
        return PITCH_LENGTH / 2.0, PITCH_WIDTH / 2.0

    @classmethod
    def _peak_from_kde(cls, xs: np.ndarray, ys: np.ndarray) -> tuple[float, float]:
        if len(xs) < 3:
            return float(np.mean(xs)), float(np.mean(ys))

        try:
            kde = gaussian_kde(np.vstack([xs, ys]))
        except np.linalg.LinAlgError:
            return float(np.mean(xs)), float(np.mean(ys))

        grid_x = np.linspace(0.0, PITCH_LENGTH, _GRID_POINTS)
        grid_y = np.linspace(0.0, PITCH_WIDTH, _GRID_POINTS)
        xx, yy = np.meshgrid(grid_x, grid_y)
        positions = np.vstack([xx.ravel(), yy.ravel()])
        density = kde(positions).reshape(xx.shape)
        peak_index = np.unravel_index(int(np.argmax(density)), density.shape)
        return float(grid_x[peak_index[1]]), float(grid_y[peak_index[0]])
