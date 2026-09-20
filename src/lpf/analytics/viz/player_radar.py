"""Dark-theme player radar: polar + ridge densities."""

from __future__ import annotations

import textwrap
from typing import Any

import numpy as np
from matplotlib import pyplot as plt
from matplotlib.figure import Figure
from scipy import stats

from lpf.analytics.data.team_colors import team_color
from lpf.analytics.naming import display_name_from_slug
from lpf.analytics.types import PlayerRadarResultDict, PlayerRadarStatsDict, RadarAxisDict
from lpf.analytics.viz.crests import draw_crest
from lpf.analytics.viz.style import FOOTER_SIZE, PITCH_BACKGROUND, SUBTITLE_SIZE, TITLE_SIZE

LINE_COLOR = "#c7d5cc"


def _spoke_radius(axis: RadarAxisDict) -> float:
    """Map a metric onto [0, 1] with the group extreme at the rim.

    Higher-is-better: 0 at zero, 1 at ``cohort_max``.
    Inverted: 1 at ``cohort_min`` (best), 0 at ``cohort_max`` (worst).
    """
    value = float(axis["value"])
    lo = float(axis["cohort_min"])
    hi = float(axis["cohort_max"])
    if axis["inverted"]:
        span = hi - lo
        if span <= 1e-9:
            return 1.0
        return float(np.clip((hi - value) / span, 0.0, 1.0))
    cap = max(hi, 1e-6)
    return float(np.clip(value / cap, 0.0, 1.0))


def radar_polygon_area(axes: list[RadarAxisDict]) -> float:
    """Area of the polar polygon using the same radii as the figure.

    With ``n`` equally spaced spokes: ``0.5 * sin(2π/n) * Σ r_i r_{i+1}``.
    A filled unit circle of spokes has area ``0.5 * n * sin(2π/n)``.
    """
    radii = [_spoke_radius(axis) for axis in axes]
    n = len(radii)
    if n < 3:
        return 0.0
    closed = radii + [radii[0]]
    return float(0.5 * np.sin(2.0 * np.pi / n) * sum(closed[i] * closed[i + 1] for i in range(n)))


def plot_from_stats(stats: PlayerRadarStatsDict) -> Figure:
    """Draw the radar figure from an already-computed stats dict."""
    axes_data = stats["axes"]
    n = max(len(axes_data), 1)
    primary = team_color(stats["equipo"], "primary")
    secondary = team_color(stats["equipo"], "secondary")

    fig = plt.figure(figsize=(16.4, max(10.5, 0.62 * n + 2.2)), facecolor=PITCH_BACKGROUND)
    outer = fig.add_gridspec(
        1, 2, width_ratios=[1.12, 1.0], wspace=0.76, left=0.15, right=0.90, top=0.74, bottom=0.10
    )
    ax_polar = fig.add_subplot(outer[0], projection="polar")
    ax_polar.set_facecolor(PITCH_BACKGROUND)
    _draw_polar(ax_polar, axes_data, primary, secondary)

    right = outer[1].subgridspec(n, 1, hspace=1.05)
    for i, axis in enumerate(axes_data):
        ax = fig.add_subplot(right[i])
        ax.set_facecolor(PITCH_BACKGROUND)
        _draw_ridge(ax, axis, primary, secondary)

    title = (
        f"{stats['jugador_name']}  ·  {display_name_from_slug(stats['equipo'])}"
    )
    subtitle = (
        f"{display_name_from_slug(stats['torneo'])}  ·  {stats['position_label']}  ·  "
        f"{stats['nineties']:.1f} 90s ({stats['appearances']} apariciones)"
    )
    header_x = 0.5
    crest_w, crest_h = 0.11, 0.09
    ax_crest = fig.add_axes((header_x - crest_w / 2, 0.90, crest_w, crest_h))
    ax_crest.set_axis_off()
    ax_crest.set_facecolor(PITCH_BACKGROUND)
    draw_crest(ax_crest, slug=stats["equipo"], x=0.5, y=0.45, zoom=0.7)
    fig.text(header_x, 0.845, title, size=TITLE_SIZE , ha="center", color="white", fontweight="bold")
    fig.text(header_x, 0.815, subtitle, size=SUBTITLE_SIZE, ha="center", color=LINE_COLOR)
    notes = ["Radio min–máx. del grupo"]
    if stats["muestra_chica"]:
        notes.append(f"muestra chica (n={stats['cohort_size']})")
    if stats["cobertura_incompleta"]:
        notes.append("cobertura incompleta")
    fig.text(0.5, 0.02, "  ·  ".join(notes), ha="center", color=LINE_COLOR, size=FOOTER_SIZE - 2)
    return fig


def _wrap_metric_label(text: str, *, width: int = 16, max_lines: int = 3) -> str:
    """Break a metric name into a few lines at spaces or slashes, not every word."""
    compact = " ".join(text.split())
    if not compact:
        return text
    softened = compact.replace("/", "/ ")
    lines: list[str] = [softened]
    for size in range(width, 40, 2):
        lines = textwrap.wrap(
            softened,
            width=size,
            break_long_words=False,
            break_on_hyphens=True,
        ) or [softened]
        if len(lines) <= max_lines:
            break
    return "\n".join(line.replace("/ ", "/").rstrip() for line in lines)


def _spoke_label_align(theta: float) -> tuple[str, str]:
    deg = float(np.degrees(theta) % 360.0)
    if deg <= 25 or deg >= 335:
        return "left", "center"
    if 75 <= deg <= 105:
        return "center", "bottom"
    if 155 <= deg <= 205:
        return "right", "center"
    if 255 <= deg <= 285:
        return "center", "top"
    if deg < 75:
        return "left", "bottom"
    if deg < 155:
        return "right", "bottom"
    if deg < 255:
        return "right", "top"
    return "left", "top"


def _draw_polar(ax: Any, axes_data: list[RadarAxisDict], primary: str, secondary: str) -> None:
    n = len(axes_data)
    theta = np.linspace(0, 2 * np.pi, n, endpoint=False)
    player = [_spoke_radius(axis) for axis in axes_data]
    player.append(player[0])
    angles = np.concatenate([theta, theta[:1]])
    ax.fill(angles, player, color=primary, alpha=0.88, zorder=2)
    ax.plot(angles, player, color=secondary, lw=2.4, zorder=3)
    ax.set_xticks(theta)
    ax.set_xticklabels([])
    ax.set_ylim(0, 1)
    ax.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels([])
    ax.tick_params(colors=LINE_COLOR)
    ax.spines["polar"].set_color(LINE_COLOR)
    ax.grid(color=LINE_COLOR, alpha=0.35)
    for angle, axis, radius in zip(theta, axes_data, player[:-1], strict=False):
        ha, va = _spoke_label_align(angle)
        ax.text(
            angle,
            1.10,
            _wrap_metric_label(axis["label"]),
            color=LINE_COLOR,
            ha=ha,
            va=va,
            fontsize=16,
            clip_on=False,
            linespacing=1.15,
        )
        ax.text(
            angle,
            max(radius * 0.72, 0.12) if radius > 0.28 else radius + 0.12,
            f"{axis['value']:.2f}",
            color="white",
            ha="center",
            va="center",
            fontsize=14,
            zorder=4,
        )


def _draw_ridge(ax: Any, axis: RadarAxisDict, primary: str, secondary: str) -> None:
    value = float(axis["value"])
    sample = np.asarray(axis["peers"], dtype=float)
    sample = sample[np.isfinite(sample)]
    if sample.size == 0:
        sample = np.array([0.0, value], dtype=float)
    xmin = 0.0 if float(np.nanmin(sample)) >= -1e-9 else float(np.nanmin(sample))
    xmax = float(np.nanpercentile(sample, 99.5)) if sample.size else value
    xmax = max(xmax, float(axis["cohort_max"]), value, 1e-6)
    if axis["unit"] == "pct" and xmax > 40:
        xmax = max(xmax, 100.0)
        xmin = 0.0
    if xmax <= xmin:
        xmax = xmin + 1.0
    xs = np.linspace(xmin, xmax, 250)
    try:
        if sample.size >= 4 and float(np.nanstd(sample)) > 1e-9:
            ys = stats.gaussian_kde(sample)(xs)
        else:
            ys = np.zeros_like(xs)
    except (np.linalg.LinAlgError, ValueError):
        ys = np.zeros_like(xs)
    ymax = float(ys.max()) if ys.max() > 0 else 1.0
    invert = bool(axis["inverted"])
    mask = xs >= value if invert else xs <= value
    ax.fill_between(xs, ys, color="#2a2e35", linewidth=0)
    ax.fill_between(xs, ys, where=mask, interpolate=True, color=primary, alpha=0.85, linewidth=0)
    ax.plot(xs, ys, color=secondary, lw=1.5)
    ax.plot(value, 0.0, marker="^", ms=7, color=secondary, clip_on=False)
    if invert:
        ax.set_xlim(xmax, xmin)
    else:
        ax.set_xlim(xmin, xmax)
    ax.set_ylim(0, ymax * 1.25)
    ax.set_yticks([])
    ax.set_xticks([xmin, xmax])
    ax.tick_params(colors=LINE_COLOR, labelsize=10)
    for spine in ax.spines.values():
        spine.set_color(LINE_COLOR)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.text(
        -0.04,
        0.5,
        _wrap_metric_label(axis["label"]),
        transform=ax.transAxes,
        fontsize=13,
        ha="right",
        va="center",
        color=LINE_COLOR,
        linespacing=1.15,
    )
    ax.text(
        1.02,
        0.62,
        f"{value:.2f}",
        transform=ax.transAxes,
        color=primary,
        fontsize=12,
        fontweight="bold",
        va="center",
    )
    ax.text(
        1.02,
        0.18,
        f"P{axis['percentile']}",
        transform=ax.transAxes,
        color=secondary,
        fontsize=11,
        va="center",
    )


def render_player_radar(stats: PlayerRadarStatsDict) -> PlayerRadarResultDict:
    figure = plot_from_stats(stats)
    result: PlayerRadarResultDict = {**stats, "figure": figure}  # type: ignore[typeddict-item]
    return result
