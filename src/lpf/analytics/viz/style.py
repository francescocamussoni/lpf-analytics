"""Shared matplotlib / mplsoccer visual style."""

from __future__ import annotations

from dataclasses import dataclass, field

from matplotlib.axes import Axes
from matplotlib.figure import Figure
from mplsoccer import Pitch

from lpf.core.coverage import CoverageSummary


def format_coverage_footer(coverage: CoverageSummary) -> str:
    """Return the figure-footer line for a coverage summary (FR-015a)."""
    return (
        f"Coverage: {coverage.complete} complete, {coverage.partial} partial, "
        f"{coverage.missing} missing, {coverage.unknown} unknown "
        f"({coverage.total} total)"
    )


def add_coverage_footer(
    fig: Figure,
    coverage: CoverageSummary,
    *,
    color: str = "#aaaaaa",
    fontsize: int = 8,
) -> None:
    """Draw the coverage summary at the bottom-left of *fig*."""
    fig.text(
        0.01,
        0.01,
        format_coverage_footer(coverage),
        ha="left",
        va="bottom",
        fontsize=fontsize,
        color=color,
    )


@dataclass
class PitchStyle:
    """Consistent pitch and colour configuration for all visualisations."""

    pitch_type: str = "statsbomb"
    pitch_color: str = "#22312b"
    line_color: str = "#c7d5cc"
    background_color: str = "#22312b"
    shot_colors: dict[str, str] = field(
        default_factory=lambda: {
            "goal": "#ffd700",
            "saved": "#2ecc71",
            "miss": "#e74c3c",
            "post": "#f39c12",
            "blocked": "#95a5a6",
        }
    )
    #: Fill colours that separate the analysed team from its opponents.
    team_colors: dict[str, str] = field(
        default_factory=lambda: {
            "equipo": "#4ea8ff",
            "rival": "#ff7043",
        }
    )
    #: Marker shape per shot outcome. Off-target attempts are drawn unfilled.
    shot_markers: dict[str, str] = field(
        default_factory=lambda: {
            "goal": "*",
            "saved": "o",
            "post": "D",
            "blocked": "X",
            "miss": "o",
        }
    )
    pass_colors: dict[str, str] = field(
        default_factory=lambda: {
            "success": "#2ecc71",
            "fail": "#e74c3c",
        }
    )
    font_family: str = "DejaVu Sans"
    title_fontsize: int = 14

    def make_pitch(self) -> Pitch:
        """Create an ``mplsoccer.Pitch`` with this style."""
        return Pitch(
            pitch_type=self.pitch_type,
            pitch_color=self.pitch_color,
            line_color=self.line_color,
        )

    def apply_title(self, ax: Axes, title: str, subtitle: str = "") -> None:
        """Apply a consistent title with the subtitle stacked underneath it."""
        heading = f"{title}\n{subtitle}" if subtitle else title
        ax.set_title(
            heading,
            fontsize=self.title_fontsize,
            fontfamily=self.font_family,
            color=self.line_color,
            pad=12,
            linespacing=1.6,
        )

    def apply_background(self, fig: Figure) -> None:
        """Match the figure background to the pitch so light text stays legible."""
        fig.patch.set_facecolor(self.background_color)

    def add_datasource_label(
        self,
        fig: Figure,
        coverage: CoverageSummary | None = None,
    ) -> None:
        """Add the data-source label and, when given, the coverage footer."""
        self.apply_background(fig)
        fig.text(
            0.99,
            0.01,
            "Source: Opta / Liga Profesional Argentina",
            ha="right",
            va="bottom",
            fontsize=8,
            color="#aaaaaa",
        )
        if coverage is not None:
            add_coverage_footer(fig, coverage)


DEFAULT_STYLE = PitchStyle()
