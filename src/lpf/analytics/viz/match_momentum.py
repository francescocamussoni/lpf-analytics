"""Match momentum figure.

One clock from 0 to 90. Home is above zero, away below. Each half is
smoothed with a Gaussian of sigma 1, so the break does not bleed across.
Does not write a PNG.
"""

from __future__ import annotations

from lpf.analytics.types import MatchMomentumPlotResultDict, MatchMomentumResultDict

_SIGMA = 1.5
_TICKS = (0, 15, 30, 45, 60, 75, 90)
_BREAK = 45


def smooth_difference(values: list[float]) -> list[float]:
    """Gaussian smooth of one half. ``sigma`` is 1, in minutes."""
    if not values:
        return []
    from scipy.ndimage import gaussian_filter1d

    smoothed = gaussian_filter1d(values, sigma=_SIGMA)
    return [float(value) for value in smoothed]


def display_minute(period: int, minute: int) -> int:
    """Second-half clocks stored below 45 are shown from 45 onward."""
    if period == 2 and minute < 45:
        return minute + 45
    return minute


def plot_match_momentum(result: MatchMomentumResultDict) -> MatchMomentumPlotResultDict:
    """Draw one match. Does not write a PNG."""
    from matplotlib import pyplot as plt

    from lpf.analytics.data.team_colors import team_color
    from lpf.analytics.data.team_registry import TeamRegistry
    from lpf.analytics.viz.crests import draw_crest
    from lpf.analytics.viz.style import (
        FONT_FAMILY,
        FOOTER_SIZE,
        PITCH_BACKGROUND,
        SUBTITLE_SIZE,
        TITLE_SIZE,
        XT_ZERO,
        format_official_score,
        jornada_label,
    )

    home = team_color(result["home_slug"], "primary")
    away = team_color(result["away_slug"], "primary")
    registry = TeamRegistry.get_instance()
    home_name = registry.display_name_for_slug(result["home_slug"], result["anio"])
    away_name = registry.display_name_for_slug(result["away_slug"], result["anio"])
    minutes, values = _clock(result)
    peak = max((abs(value) for value in values), default=0.0)
    limit = max(0.02, peak) * 1.35
    last = max(minutes) if minutes else _TICKS[-1]
    right = max(_TICKS[-1], last) + 1

    fig = plt.figure(figsize=(12.2, 6.2), facecolor=PITCH_BACKGROUND)
    ax_head = fig.add_axes((0.16, 0.86, 0.78, 0.12))
    ax_crests = fig.add_axes((0.02, 0.14, 0.12, 0.68))
    ax = fig.add_axes((0.16, 0.14, 0.78, 0.68))
    ax_foot = fig.add_axes((0.16, 0.02, 0.78, 0.08))
    for chrome in (ax_head, ax_crests, ax_foot):
        _chrome(chrome, PITCH_BACKGROUND)

    score = format_official_score(result["score"]["home"], result["score"]["away"])
    left = -0.5
    title_x = (_BREAK - left) / (right - left)
    ax_head.text(
        title_x,
        0.62,
        f"{home_name}  {score}  {away_name}",
        ha="center",
        va="center",
        color=XT_ZERO,
        fontsize=TITLE_SIZE,
        fontfamily=FONT_FAMILY,
        fontweight="bold",
    )
    ax_head.text(
        title_x,
        0.18,
        jornada_label(result["fecha"]),
        ha="center",
        va="center",
        color=XT_ZERO,
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    draw_crest(ax_crests, result["home_slug"], 0.5, 0.62, 0.32, anio=result["anio"])
    draw_crest(ax_crests, result["away_slug"], 0.5, 0.38, 0.32, anio=result["anio"])
    ax_foot.text(
        title_x,
        0.55,
        "Momentum",
        ha="center",
        va="center",
        color=XT_ZERO,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )

    ax.set_label("momentum")
    ax.set_facecolor(PITCH_BACKGROUND)
    ax.fill_between(
        minutes,
        values,
        0,
        where=[value >= 0 for value in values],
        color=home,
        interpolate=True,
        edgecolor="white",
        linewidth=1.0,
        zorder=2,
    )
    ax.fill_between(
        minutes,
        values,
        0,
        where=[value <= 0 for value in values],
        color=away,
        interpolate=True,
        edgecolor="white",
        linewidth=1.0,
        zorder=2,
    )
    ax.axhline(0, color=XT_ZERO, linewidth=0.8, zorder=2)
    ax.plot([_BREAK, _BREAK], [0, limit], color=XT_ZERO, linestyle=(0, (1.2, 2.4)), linewidth=1.0, zorder=3)
    ax.set_xlim(-0.5, right)
    ax.set_ylim(-limit, limit)
    ax.set_xticks(list(_TICKS))
    ax.set_yticks([])
    ax.tick_params(axis="x", length=0, colors=XT_ZERO, labelsize=FOOTER_SIZE, pad=6)
    for tick in ax.get_xticklabels():
        tick.set_fontfamily(FONT_FAMILY)
    for spine in ax.spines.values():
        spine.set_visible(False)
    _mark_goals(ax, result, minutes, values, limit, home, away)
    return {"figure": fig, "source": result["source"]}


def _clock(result: MatchMomentumResultDict) -> tuple[list[int], list[float]]:
    """One increasing clock. Half-time restarts the mean. Stoppage after 45 stays in its half."""
    by_minute: dict[int, float] = {}
    for period in result["periods"]:
        labels = [display_minute(period["period"], minute) for minute in period["minutes"]]
        smoothed = smooth_difference(period["difference"])
        for label, value in zip(labels, smoothed, strict=True):
            if period["period"] == 1 and label > _BREAK:
                continue
            by_minute[label] = value
    minutes = sorted(by_minute)
    return minutes, [by_minute[minute] for minute in minutes]


def _mark_goals(
    ax,
    result: MatchMomentumResultDict,
    minutes: list[int],
    values: list[float],
    limit: float,
    home: str,
    away: str,
) -> None:
    height = {minute: value for minute, value in zip(minutes, values, strict=True)}
    floor = -limit * 0.92
    for goal in result["goals"]:
        minute = display_minute(goal["period"], goal["minute"])
        start = height.get(minute, 0.0)
        if start <= floor:
            continue
        color = home if goal["team"] == result["home_slug"] else away
        ax.plot(
            [minute, minute],
            [start, floor],
            color=color,
            linestyle=(0, (1.2, 2.2)),
            linewidth=1.15,
            zorder=4,
            solid_capstyle="round",
        )
        ax.scatter([minute], [floor], s=28, color=color, zorder=5)


def _chrome(ax, color: str) -> None:
    ax.set_facecolor(color)
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
