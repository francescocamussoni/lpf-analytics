"""Tournament team radar / pizza chart analysis."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
from mplsoccer import PyPizza
from scipy.stats import percentileofscore

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xg import FallbackXGStrategy
from lpf.analytics.types import RadarStatsDict
from lpf.analytics.viz.style import add_coverage_footer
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

METRIC_LABELS: list[str] = [
    "Shots\n/90",
    "SoT\n/90",
    "Goals\n/90",
    "xG\n/90",
    "Passes\n/90",
    "Pass %",
    "Tackles\n/90",
    "Dribbles\n/90",
]


class RadarAnalyzer(BaseAnalyzer):
    """
    Compute per-90 team metrics and render a tournament radar chart.

    Adaptation Notes
    ----------------
    Reference: ``Soccermatics/3_scouting/1_radar_plots/plot_RadarPlot.py``
    (WyScout/StatsBomb player radars). Team-level metrics are derived from Opta
    event type mappings (see ``research.md`` Decision 6) instead of WyScout
    action counts. ``mplsoccer.PyPizza`` renders the chart in place of the
    reference matplotlib polar implementation.
    """

    def __init__(self) -> None:
        self._xg_strategy = FallbackXGStrategy()

    def run(  # type: ignore[override]
        self,
        team_events: dict[str, list[CanonicalEvent]],
        match_counts: dict[str, int],
        *,
        torneo: str,
        coverage: CoverageSummary,
        equipo: str | None = None,
        **kwargs: Any,
    ) -> AnalysisResult:
        """
        Build per-90 metrics and render a pizza chart for one tournament.

        Parameters
        ----------
        team_events : dict[str, list[CanonicalEvent]]
            Canonical events keyed by team slug.
        match_counts : dict[str, int]
            Number of matches played per team slug.
        torneo : str
            Tournament slug.
        coverage : CoverageSummary
            Aggregated delivery coverage for the tournament (all teams).
        equipo : str | None, optional
            Team slug to highlight on the chart.
        **kwargs : Any
            Unused. Accepted for ``BaseAnalyzer`` interface compatibility.

        Returns
        -------
        fig : matplotlib.figure.Figure
            ``PyPizza`` figure.
        stats : RadarStatsDict
            Raw per-90 metrics for every team in the tournament.

        """
        if not team_events:
            raise ValueError(f"No teams found for torneo '{torneo}'")

        metric_fns = self._metric_functions()
        per90_metrics: dict[str, dict[str, float]] = {}
        for team_slug, events in team_events.items():
            minutes = match_counts.get(team_slug, 0) * 90
            per90_metrics[team_slug] = self.compute_per90(events, metric_fns, minutes)

        percentiles = self._percentile_ranks(per90_metrics)
        highlight = equipo if equipo in per90_metrics else next(iter(per90_metrics))

        fig, _ax = self._render_pizza(percentiles, highlight=highlight, torneo=torneo)
        add_coverage_footer(fig, coverage)

        stats = RadarStatsDict(
            metrics=per90_metrics,
            metric_names=METRIC_NAMES.copy(),
            torneo=torneo,
            coverage=coverage,
        )
        return fig, stats

    @staticmethod
    def compute_per90(
        events: list[CanonicalEvent],
        metric_fns: dict[str, Callable[[list[CanonicalEvent]], float]],
        minutes_played: float,
    ) -> dict[str, float]:
        """
        Compute raw or per-90 metric values for one team.

        Parameters
        ----------
        events : list[CanonicalEvent]
            All canonical events for the team in the tournament.
        metric_fns : dict[str, Callable]
            Metric name to counting function mapping.
        minutes_played : float
            Total minutes played by the team across the sample.

        Returns
        -------
        dict[str, float]
            Metric values, scaled to per-90 where appropriate.

        """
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
        return float(sum(self._xg_strategy.predict(shots)))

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

    @staticmethod
    def _percentile_ranks(
        per90_metrics: dict[str, dict[str, float]],
    ) -> dict[str, list[float]]:
        percentiles: dict[str, list[float]] = {team: [] for team in per90_metrics}
        for metric_name in METRIC_NAMES:
            values = [per90_metrics[team][metric_name] for team in per90_metrics]
            for team in per90_metrics:
                rank = float(
                    percentileofscore(values, per90_metrics[team][metric_name], kind="rank")
                )
                percentiles[team].append(rank)
        return percentiles

    @staticmethod
    def _render_pizza(
        percentiles: dict[str, list[float]],
        *,
        highlight: str,
        torneo: str,
    ):
        pizza = PyPizza(
            METRIC_LABELS,
            min_range=[0] * len(METRIC_NAMES),
            max_range=[100] * len(METRIC_NAMES),
        )
        highlight_values = percentiles[highlight]
        fig, ax = pizza.make_pizza(
            highlight_values,
            figsize=(10, 10),
            param_location=110,
            kwargs_slices={
                "facecolor": "#e74c3c",
                "edgecolor": "#ffffff",
                "linewidth": 2,
                "alpha": 0.85,
                "zorder": 3,
            },
            kwargs_params={"color": "#ffffff", "fontsize": 10},
            kwargs_values={"color": "#ffffff", "fontsize": 9},
        )

        theta = np.array(pizza.get_theta())
        width = 2 * np.pi / len(METRIC_NAMES)
        for team_slug, team_values in percentiles.items():
            if team_slug == highlight:
                continue
            ax.bar(
                theta,
                team_values,
                width=width * 0.85,
                bottom=0,
                color="#bdbdbd",
                edgecolor="#757575",
                linewidth=1.2,
                alpha=0.35,
                zorder=1,
                align="center",
            )

        fig.suptitle(f"Team radar — {torneo}", fontsize=14, color="white", y=0.98)
        fig.text(
            0.5,
            0.93,
            f"Highlighted: {highlight}",
            ha="center",
            fontsize=11,
            color="#cccccc",
        )
        plt.tight_layout()
        return fig, ax
