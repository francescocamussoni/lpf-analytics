"""Shared header, footer, and coverage helpers."""

from __future__ import annotations

from typing import Any

from lpf.analytics.viz.style import (
    ATTACK_LABEL,
    COVERAGE_INCOMPLETE_LABEL,
    FONT_FAMILY,
    FOOTER_SIZE,
    LEAGUE_NAME,
    STAMP_COLOR,
    SUBTITLE_SIZE,
    format_unlocated,
)
from lpf.core.coverage import Coverage, CoverageSummary


def league_line(anio: str | int | None) -> str:
    text = "" if anio is None else str(anio)
    if len(text) == 4 and text.isdigit():
        return f"{LEAGUE_NAME} — {int(text)}"
    return LEAGUE_NAME


def stamp_incomplete_coverage(ax_head: Any) -> None:
    """Header stamp shared by shot maps and pass maps."""
    ax_head.text(
        0.5,
        0.02,
        COVERAGE_INCOMPLETE_LABEL,
        ha="center",
        va="bottom",
        color=STAMP_COLOR,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )


def stamp_unlocated(ax_foot: Any, count: int) -> None:
    """Footer notice shared by shot maps and pass maps."""
    if not count:
        return
    ax_foot.text(
        0.5,
        0.08,
        format_unlocated(count),
        ha="center",
        va="center",
        color=STAMP_COLOR,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )


def attack_direction(ax: Any, *, attacks_left: bool) -> None:
    """Arrow under the pitch: home attacks left, away attacks right."""
    y = 0.96
    start, end = (0.62, 0.38) if attacks_left else (0.38, 0.62)
    ax.annotate(
        "",
        xy=(end, y),
        xytext=(start, y),
        xycoords="axes fraction",
        textcoords="axes fraction",
        arrowprops={
            "arrowstyle": "-|>",
            "color": "#c7d5cc",
            "lw": 1.6,
            "mutation_scale": 14,
        },
        annotation_clip=False,
    )
    ax.text(
        0.5,
        0.86,
        ATTACK_LABEL,
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )


def club_venue(equipo: str, home_slug: str, away_slug: str) -> str | None:
    if equipo == home_slug:
        return "home"
    if equipo == away_slug:
        return "away"
    return None


def summary_from_meta(coverage: Coverage) -> CoverageSummary:
    return CoverageSummary(
        complete=int(coverage is Coverage.complete),
        partial=int(coverage is Coverage.partial),
        missing=int(coverage is Coverage.missing),
        unknown=int(coverage is Coverage.unknown),
        total=1,
    )


def cobertura_incompleta(summary: CoverageSummary) -> bool:
    return (summary.partial + summary.missing + summary.unknown) > 0
