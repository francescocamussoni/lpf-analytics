"""Analyzer factory with lazy imports."""

from __future__ import annotations

from typing import Literal

from lpf.analytics.analysis.base import BaseAnalyzer

AnalyzerKind = Literal["shots", "passes", "network", "heatmap", "xg", "radar"]


class AnalyzerFactory:
    """Create analyzer instances by kind."""

    @staticmethod
    def create(kind: AnalyzerKind) -> BaseAnalyzer:
        """
        Return an analyzer instance for the given kind.

        Raises
        ------
        NotImplementedError
            If the analyzer module has not been implemented yet.

        """
        if kind == "shots":
            from lpf.analytics.analysis.shots import ShotAnalyzer

            return ShotAnalyzer()
        if kind == "passes":
            from lpf.analytics.analysis.passes import PassAnalyzer

            return PassAnalyzer()
        if kind == "network":
            from lpf.analytics.analysis.pass_network import NetworkAnalyzer

            return NetworkAnalyzer()
        if kind == "heatmap":
            from lpf.analytics.analysis.pass_heatmap import HeatmapAnalyzer

            return HeatmapAnalyzer()
        if kind == "xg":
            from lpf.analytics.analysis.xg_model import XGModelAnalyzer

            return XGModelAnalyzer()
        if kind == "radar":
            from lpf.analytics.analysis.radar import RadarAnalyzer

            return RadarAnalyzer()

        raise ValueError(f"Unknown analyzer kind: {kind}")
