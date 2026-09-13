"""Pass origin heat map analysis."""

from __future__ import annotations

from typing import Any

import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import gaussian_kde

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.types import HeatmapStatsDict
from lpf.analytics.viz.style import DEFAULT_STYLE, PitchStyle
from lpf.core.coverage import CoverageSummary

_PITCH_LENGTH = 120.0
_PITCH_WIDTH = 80.0
_GRID_POINTS = 120


class HeatmapAnalyzer(BaseAnalyzer):
    """
    Plot a KDE heat map of pass origins and compute peak-zone statistics.

    Adaptation Notes
    ----------------
    Reference: ``Soccermatics/1_visualizing_data/4_passing_heat_maps/plot_PassHeatMap.ipynb``
    (StatsBomb data via ``Sbopen``). StatsBomb ``pass.location`` maps to Opta ``(x, y)``
    coordinates normalised to StatsBomb pitch space by ``OptaTranslator``. Density is
    estimated with ``scipy.stats.gaussian_kde`` and rendered via ``mplsoccer.Pitch.kdeplot``.
    """

    def run(  # type: ignore[override]
        self,
        events: list[CanonicalEvent],
        *,
        equipo: str,
        scope: str,
        title: str,
        coverage: CoverageSummary,
        style: PitchStyle | None = None,
        **kwargs: Any,
    ) -> AnalysisResult:
        """
        Plot a pass-origin heat map and return statistics.

        Parameters
        ----------
        events : list[CanonicalEvent]
            Canonical events for the team in the selected scope.
        equipo : str
            Team slug (used in titles).
        scope : str
            Analytical scope: ``"tournament"`` or ``"match"``.
        title : str
            Figure title.
        coverage : CoverageSummary
            Aggregated delivery coverage for the resolved match scope.
        style : PitchStyle | None, optional
            Visual style configuration. Defaults to ``DEFAULT_STYLE``.
        **kwargs : Any
            Unused. Accepted for ``BaseAnalyzer`` interface compatibility.

        Returns
        -------
        fig : matplotlib.figure.Figure
            Pitch figure with KDE heat map overlay.
        stats : HeatmapStatsDict
            Aggregated heat map statistics.

        """
        style = style or DEFAULT_STYLE
        passes = [event for event in events if event.type_name == "pass"]

        pitch = style.make_pitch()
        fig, ax = pitch.draw(figsize=(10, 7))

        peak_x, peak_y = self._default_peak()
        if not passes:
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
        elif len(passes) == 1:
            peak_x, peak_y = passes[0].x, passes[0].y
            pitch.scatter(
                [peak_x],
                [peak_y],
                s=400,
                c="#e74c3c",
                ax=ax,
                edgecolors="white",
                linewidths=0.8,
                alpha=0.9,
                zorder=3,
            )
        else:
            xs = np.array([event.x for event in passes], dtype=float)
            ys = np.array([event.y for event in passes], dtype=float)
            try:
                pitch.kdeplot(xs, ys, ax=ax, cmap="Reds", fill=True, alpha=0.6, zorder=2)
            except (np.linalg.LinAlgError, ValueError):
                pitch.scatter(
                    xs,
                    ys,
                    s=300,
                    c="#e74c3c",
                    ax=ax,
                    edgecolors="white",
                    linewidths=0.8,
                    alpha=0.9,
                    zorder=3,
                )
            peak_x, peak_y = self._peak_from_kde(xs, ys)

        subtitle = f"{equipo} · scope: {scope}"
        style.apply_title(ax, title, subtitle=subtitle)
        style.add_datasource_label(fig, coverage=coverage)
        plt.tight_layout()

        stats = HeatmapStatsDict(
            total_passes=len(passes),
            peak_zone_x=float(peak_x),
            peak_zone_y=float(peak_y),
            scope=scope,
            coverage=coverage,
        )
        return fig, stats

    @staticmethod
    def _default_peak() -> tuple[float, float]:
        return _PITCH_LENGTH / 2.0, _PITCH_WIDTH / 2.0

    @classmethod
    def _peak_from_kde(cls, xs: np.ndarray, ys: np.ndarray) -> tuple[float, float]:
        if len(xs) < 3:
            return float(np.mean(xs)), float(np.mean(ys))

        try:
            kde = gaussian_kde(np.vstack([xs, ys]))
        except np.linalg.LinAlgError:
            return float(np.mean(xs)), float(np.mean(ys))

        grid_x = np.linspace(0.0, _PITCH_LENGTH, _GRID_POINTS)
        grid_y = np.linspace(0.0, _PITCH_WIDTH, _GRID_POINTS)
        xx, yy = np.meshgrid(grid_x, grid_y)
        positions = np.vstack([xx.ravel(), yy.ravel()])
        density = kde(positions).reshape(xx.shape)
        peak_index = np.unravel_index(int(np.argmax(density)), density.shape)
        return float(grid_x[peak_index[1]]), float(grid_y[peak_index[0]])
