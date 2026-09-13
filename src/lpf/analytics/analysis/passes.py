"""Pass map analysis and statistics."""

from __future__ import annotations

import math
from typing import Any

import matplotlib.pyplot as plt

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.types import PassStatsDict
from lpf.analytics.viz.style import DEFAULT_STYLE, PitchStyle
from lpf.core.coverage import CoverageSummary

_GOAL_X = 120.0
_GOAL_Y = 40.0
_PROGRESSIVE_THRESHOLD_YARDS = 10.0


class PassAnalyzer(BaseAnalyzer):
    """
    Plot pass arrows and compute pass statistics for a single match.

    Adaptation Notes
    ----------------
    Reference: ``Soccermatics/1_visualizing_data/2_plotting_passes/plot_PlottingPasses.ipynb``
    (StatsBomb data via ``Sbopen``). StatsBomb ``pass.end_location`` maps to Opta
    qualifier IDs 72 (end_x) and 73 (end_y), decoded into StatsBomb pitch space
    by ``OptaTranslator``. StatsBomb ``pass.outcome.name`` maps to Opta ``outcome``
    derived from the event outcome field for pass events.
    """

    def run(  # type: ignore[override]
        self,
        events: list[CanonicalEvent],
        *,
        equipo: str,
        partido: str,
        title: str,
        coverage: CoverageSummary,
        subtitle: str | None = None,
        jugador_id: str | None = None,
        jugador_name: str | None = None,
        style: PitchStyle | None = None,
        **kwargs: Any,
    ) -> AnalysisResult:
        """
        Plot pass arrows and return statistics.

        Parameters
        ----------
        events : list[CanonicalEvent]
            Canonical events for the team in the selected match.
        equipo : str
            Team slug (used in titles).
        partido : str
            Match identifier.
        title : str
            Figure title.
        coverage : CoverageSummary
            Aggregated delivery coverage for the resolved match (``total == 1``).
        subtitle : str | None, optional
            Secondary heading line. Defaults to the team slug and match ID.
        jugador_id : str | None, optional
            Opta player ID when the plot is scoped to one player.
        jugador_name : str | None, optional
            Display name for ``jugador_id``.
        style : PitchStyle | None, optional
            Visual style configuration. Defaults to ``DEFAULT_STYLE``.
        **kwargs : Any
            Unused. Accepted for ``BaseAnalyzer`` interface compatibility.

        Returns
        -------
        fig : matplotlib.figure.Figure
            Pitch figure with pass arrows.
        stats : PassStatsDict
            Aggregated pass statistics.

        """
        style = style or DEFAULT_STYLE
        passes = [e for e in events if e.type_name == "pass"]

        pitch = style.make_pitch()
        fig, ax = pitch.draw(figsize=(10, 7))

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
        else:
            for pass_event in passes:
                if pass_event.end_x is None or pass_event.end_y is None:
                    continue
                outcome = pass_event.outcome or "success"
                color = style.pass_colors.get(
                    "success" if outcome == "success" else "fail",
                    style.pass_colors["success"],
                )
                pitch.arrows(
                    pass_event.x,
                    pass_event.y,
                    pass_event.end_x,
                    pass_event.end_y,
                    ax=ax,
                    color=color,
                    alpha=0.7,
                    width=2,
                    headwidth=4,
                    headlength=4,
                    zorder=3,
                )

        style.apply_title(ax, title, subtitle=subtitle or f"{equipo} · match {partido}")
        style.add_datasource_label(fig, coverage=coverage)
        plt.tight_layout()

        stats = self._compute_stats(
            passes,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
            coverage=coverage,
        )
        return fig, stats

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
