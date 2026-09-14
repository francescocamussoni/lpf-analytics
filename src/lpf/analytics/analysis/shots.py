"""Shot location analysis and statistics."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from lpf.analytics.analysis.base import AnalysisResult, BaseAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xg import XGStrategy
from lpf.analytics.types import ShotStatsDict
from lpf.analytics.viz.style import DEFAULT_STYLE, PitchStyle
from lpf.core.coverage import CoverageSummary

_PITCH_LENGTH = 120.0
_PITCH_WIDTH = 80.0

# Outcomes drawn as unfilled markers because the ball never reached the goal.
_OFF_TARGET_OUTCOMES = frozenset({"miss", "post", "blocked"})

# Shot outcomes from most to least prominent. Drives both the stacking order on
# the pitch and the order of the legend entries, so the two never disagree.
_OUTCOMES_BY_PROMINENCE = (
    ("goal", "Gol"),
    ("saved", "Al arco"),
    ("post", "Al palo"),
    ("miss", "Desviado"),
    ("blocked", "Bloqueado"),
)

_BASE_ZORDER = 3
_OUTCOME_ZORDER = {
    outcome: _BASE_ZORDER + len(_OUTCOMES_BY_PROMINENCE) - index
    for index, (outcome, _label) in enumerate(_OUTCOMES_BY_PROMINENCE)
}


class ShotAnalyzer(BaseAnalyzer):
    """
    Plot shot locations and compute shot statistics.

    The analysed team always attacks towards the right-hand goal and opponents
    towards the left, so both halves of a match read in the same direction.

    Adaptation Notes
    ----------------
    Reference: ``Soccermatics/1_visualizing_data/1_plotting_shots/plot_PlottingShots.py``
    (StatsBomb data via ``Sbopen``). StatsBomb ``shot.statsbomb_xg`` is replaced by
    an injectable ``XGStrategy`` (``FallbackXGStrategy`` or ``ModelXGStrategy``).
    StatsBomb ``outcome_name`` maps to the Opta attempt event codes for misses,
    woodwork, saved attempts and goals. Shot end coordinates are not available
    in Opta F24 and are not plotted.
    """

    def run(  # type: ignore[override]
        self,
        events: list[CanonicalEvent],
        *,
        equipo: str,
        scope: str,
        title: str,
        xg_strategy: XGStrategy,
        coverage: CoverageSummary,
        subtitle: str | None = None,
        rival_events: list[CanonicalEvent] | None = None,
        jugador_id: str | None = None,
        jugador_name: str | None = None,
        style: PitchStyle | None = None,
        equipo_label: str | None = None,
        rival_label: str | None = None,
        left_crest: Path | None = None,
        right_crest: Path | None = None,
        **kwargs: Any,
    ) -> AnalysisResult:
        """
        Plot shots and return statistics.

        Parameters
        ----------
        events : list[CanonicalEvent]
            All canonical events for the team in the selected scope.
        equipo : str
            Team slug (used in titles).
        scope : str
            Analytical scope: ``"team"``, ``"tournament"``, or ``"match"``.
        title : str
            Figure title.
        xg_strategy : XGStrategy
            Strategy used to estimate xG per shot.
        coverage : CoverageSummary
            Aggregated delivery coverage for the resolved match scope.
        subtitle : str | None, optional
            Secondary heading line. Defaults to the team slug and scope.
        rival_events : list[CanonicalEvent] | None, optional
            Opponent events. When supplied, their shots are mirrored onto the
            left-hand goal and drawn in the opponent colour.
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
            Pitch figure with shot markers.
        stats : ShotStatsDict
            Aggregated shot statistics.

        """
        style = style or DEFAULT_STYLE
        shots = self._select_shots(events)
        rival_shots = self._select_shots(rival_events or [])
        xg_values = xg_strategy.predict(shots) if shots else []

        pitch = style.make_pitch()
        fig, ax = pitch.draw(figsize=(10, 7))

        if not shots and not rival_shots:
            ax.text(
                _PITCH_LENGTH / 2,
                _PITCH_WIDTH / 2,
                "No data",
                ha="center",
                va="center",
                fontsize=14,
                color="white",
                fontfamily=style.font_family,
            )
        else:
            self._draw_shots(
                pitch, ax, shots, xg_values, style.team_colors["equipo"], style, mirror=False
            )
            if rival_shots:
                rival_xg = xg_strategy.predict(rival_shots)
                self._draw_shots(
                    pitch,
                    ax,
                    rival_shots,
                    rival_xg,
                    style.team_colors["rival"],
                    style,
                    mirror=True,
                )
            self._add_legend(
                ax,
                style,
                equipo_label or equipo,
                jugador_name,
                shots,
                rival_shots,
                rival_label=rival_label,
            )

        style.apply_plot_header(
            ax,
            title,
            subtitle=subtitle or "",
            left_crest=left_crest,
            right_crest=right_crest,
        )
        style.add_datasource_label(fig, coverage=coverage)
        plt.tight_layout()
        # Reserve room for the two legend rows so they clear the source label.
        adjust: dict[str, float] = {"bottom": 0.18}
        if left_crest is not None or right_crest is not None:
            adjust["top"] = 0.86
        fig.subplots_adjust(**adjust)
        style.add_header_crests(fig, left_crest=left_crest, right_crest=right_crest)

        stats = self._compute_stats(
            shots,
            xg_values,
            scope,
            jugador_id=jugador_id,
            jugador_name=jugador_name,
            coverage=coverage,
        )
        return fig, stats

    @staticmethod
    def _select_shots(events: list[CanonicalEvent]) -> list[CanonicalEvent]:
        """Return genuine attempts on goal, excluding own goals."""
        return [e for e in events if e.type_name == "shot" and not e.own_goal]

    def _draw_shots(
        self,
        pitch: Any,
        ax: Any,
        shots: list[CanonicalEvent],
        xg_values: list[float],
        color: str,
        style: PitchStyle,
        *,
        mirror: bool,
    ) -> None:
        """
        Scatter one team's attempts, mirroring opponents onto the left goal.

        Markers are stacked by outcome rather than by chronological order, so a
        late blocked attempt can never hide an earlier goal.
        """
        for shot, xg in zip(shots, xg_values, strict=True):
            outcome = shot.outcome or "miss"
            x = _PITCH_LENGTH - shot.x if mirror else shot.x
            y = _PITCH_WIDTH - shot.y if mirror else shot.y
            marker = style.shot_markers.get(outcome, "o")
            off_target = outcome in _OFF_TARGET_OUTCOMES
            base_size = 90.0 + xg * 420.0
            pitch.scatter(
                x,
                y,
                s=base_size * (2.2 if outcome == "goal" else 1.0),
                marker=marker,
                facecolors="none" if off_target else color,
                edgecolors=color if off_target else "white",
                linewidths=1.4 if off_target else 0.8,
                ax=ax,
                alpha=0.9,
                zorder=_OUTCOME_ZORDER.get(outcome, _BASE_ZORDER),
            )

    def _add_legend(
        self,
        ax: Any,
        style: PitchStyle,
        equipo: str,
        jugador_name: str | None,
        shots: list[CanonicalEvent],
        rival_shots: list[CanonicalEvent],
        *,
        rival_label: str | None = None,
    ) -> None:
        """
        Draw two stacked legend rows: team colours, then shot outcomes.

        Splitting them keeps a colour swatch from being read as an outcome
        marker. Outcome entries are generated from ``style.shot_markers``, so
        every shape drawn on the pitch is documented, and each entry carries its
        count for the analysed team or player.
        """
        team_handles = [
            Line2D(
                [],
                [],
                marker="s",
                linestyle="none",
                markerfacecolor=style.team_colors["equipo"],
                markeredgecolor="white",
                markersize=9,
                label=f"{jugador_name or equipo} → ({len(shots)})",
            )
        ]
        if rival_shots:
            opponent = rival_label or "Rivales"
            team_handles.append(
                Line2D(
                    [],
                    [],
                    marker="s",
                    linestyle="none",
                    markerfacecolor=style.team_colors["rival"],
                    markeredgecolor="white",
                    markersize=9,
                    label=f"← {opponent} ({len(rival_shots)})",
                )
            )

        counts = Counter(shot.outcome or "miss" for shot in shots)
        outcome_handles = [
            Line2D(
                [],
                [],
                marker=style.shot_markers.get(outcome, "o"),
                linestyle="none",
                markerfacecolor="none" if outcome in _OFF_TARGET_OUTCOMES else "white",
                markeredgecolor="white",
                markersize=14 if outcome == "goal" else 9,
                label=f"{label} ({counts.get(outcome, 0)})",
            )
            for outcome, label in self._legend_outcomes(style)
        ]

        ax.add_artist(self._legend_row(ax, team_handles, y=-0.02))
        self._legend_row(ax, outcome_handles, y=-0.09)

    @staticmethod
    def _legend_outcomes(style: PitchStyle) -> list[tuple[str, str]]:
        """Outcomes to document, most prominent first, including custom ones."""
        known = dict(_OUTCOMES_BY_PROMINENCE)
        entries = [
            (outcome, label) for outcome, label in _OUTCOMES_BY_PROMINENCE
            if outcome in style.shot_markers
        ]
        entries += [
            (outcome, outcome.replace("_", " ").capitalize())
            for outcome in style.shot_markers
            if outcome not in known
        ]
        return entries

    @staticmethod
    def _legend_row(ax: Any, handles: list[Line2D], *, y: float) -> Any:
        """Place one single-row legend below the pitch."""
        legend = ax.legend(
            handles=handles,
            loc="upper center",
            bbox_to_anchor=(0.5, y),
            ncol=len(handles),
            frameon=False,
            fontsize=8,
        )
        for text in legend.get_texts():
            text.set_color("#c7d5cc")
        return legend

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
