"""Shared horizontal bars: header, club colour, and a footer clear of the ticks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence


@dataclass(frozen=True)
class BarHeader:
    """Title band. A crest is drawn only when ``crest_slug`` is set."""

    title: str
    subtitle: str
    detail: str | None = None
    crest_slug: str | None = None
    crest_year: int | None = None


def club_bar_color(equipo: str | None) -> str:
    """Club primary when the bars belong to one club. League charts stay on the xT green."""
    from lpf.analytics.viz.style import XT_RATING_BAR

    if not equipo:
        return XT_RATING_BAR
    from lpf.analytics.data.team_colors import team_color

    return team_color(equipo, "primary")


def season_header(
    *,
    anio: int | None,
    torneo: str,
    equipo: str | None = None,
    detail: str | None = None,
) -> BarHeader:
    """League title, or the club name and crest when the bars are one club's."""
    from lpf.analytics.naming import display_name_from_slug
    from lpf.analytics.viz.shot_map import _league_line

    phase = display_name_from_slug(torneo)
    line = f"{phase}  ·  {detail}" if detail else phase
    if equipo:
        from lpf.analytics.data.team_registry import TeamRegistry

        return BarHeader(
            title=TeamRegistry.get_instance().display_name_for_slug(equipo, anio),
            subtitle=_league_line(anio),
            detail=line,
            crest_slug=equipo,
            crest_year=anio,
        )
    return BarHeader(title=_league_line(anio), subtitle=line)


def draw_ranked_bars(
    rows: Sequence[dict[str, Any]],
    *,
    values: Sequence[float],
    names: Sequence[str],
    published: Sequence[str],
    xlabel: str,
    footer: str,
    header: BarHeader,
    bar_color: str,
    label_gid: str,
) -> Any:
    """Best-first rows. The first bar is drawn at the top. Does not write a file."""
    from matplotlib import pyplot as plt

    from lpf.analytics.viz.crests import draw_crest
    from lpf.analytics.viz.style import (
        FONT_FAMILY,
        FOOTER_SIZE,
        PITCH_BACKGROUND,
        SUBTITLE_SIZE,
        TITLE_SIZE,
        XT_ZERO,
    )

    header_in = 0.9
    bar_in = max(3.5, 0.45 * max(len(rows), 1))
    foot_in = 0.72
    head_gap_in = 0.12
    foot_gap_in = 0.38
    top_in = 0.04
    total_in = header_in + bar_in + foot_in + head_gap_in + foot_gap_in + top_in
    fig = plt.figure(figsize=(10, total_in), facecolor=PITCH_BACKGROUND)
    y = total_in - top_in - header_in
    ax_head = fig.add_axes((0.22, y / total_in, 0.72, header_in / total_in))
    y -= head_gap_in + bar_in
    ax = fig.add_axes((0.22, y / total_in, 0.72, bar_in / total_in))
    y -= foot_gap_in + foot_in
    ax_foot = fig.add_axes((0.22, y / total_in, 0.72, foot_in / total_in))

    _draw_header(ax_head, header, draw_crest=draw_crest)
    ax.set_facecolor(PITCH_BACKGROUND)
    positions = list(range(len(rows)))
    ax.barh(positions, list(values), color=bar_color)
    ax.set_yticks(positions, list(names))
    ax.tick_params(axis="x", pad=2)
    ax.tick_params(colors=XT_ZERO)
    for tick in ax.get_yticklabels():
        tick.set_fontfamily(FONT_FAMILY)
    for spine in ax.spines.values():
        spine.set_color(XT_ZERO)
    if values:
        low = min(0.0, min(values))
        high = max(0.0, max(values))
        span = (high - low) or 1.0
        left = low - span * 0.16 if low < 0 else low
        ax.set_xlim(left, high + span * 0.22)
    for index, (value, text) in enumerate(zip(values, published, strict=True)):
        if value < 0:
            shown, ha = f"{text}  ", "right"
        else:
            shown, ha = f"  {text}", "left"
        label = ax.text(
            value,
            index,
            shown,
            va="center",
            ha=ha,
            color=XT_ZERO,
            fontsize=9,
            fontfamily=FONT_FAMILY,
            clip_on=False,
        )
        label.set_gid(label_gid)
    # barh paints the first row at the bottom. Rows arrive best-first.
    ax.margins(y=0)
    if rows:
        ax.set_ylim(-0.65, len(rows) - 0.35)
    ax.invert_yaxis()

    ax_foot.set_xlim(0, 1)
    ax_foot.set_ylim(0, 1)
    ax_foot.axis("off")
    ax_foot.set_facecolor(PITCH_BACKGROUND)
    ax_foot.text(
        0.5,
        0.74,
        xlabel,
        ha="center",
        va="center",
        color=XT_ZERO,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    ax_foot.text(
        0.5,
        0.28,
        footer,
        ha="center",
        va="center",
        color=XT_ZERO,
        fontsize=FOOTER_SIZE,
        fontfamily=FONT_FAMILY,
    )
    return fig


def _draw_header(ax_head: Any, header: BarHeader, *, draw_crest: Any) -> None:
    from lpf.analytics.viz.style import (
        FONT_FAMILY,
        PITCH_BACKGROUND,
        SUBTITLE_SIZE,
        TITLE_SIZE,
    )

    ax_head.set_xlim(0, 1)
    ax_head.set_ylim(0, 1)
    ax_head.axis("off")
    ax_head.set_facecolor(PITCH_BACKGROUND)
    ax_head.text(
        0.5,
        0.62,
        header.title,
        ha="center",
        va="center",
        color="white",
        fontsize=TITLE_SIZE,
        fontfamily=FONT_FAMILY,
        fontweight="bold",
    )
    ax_head.text(
        0.5,
        0.33,
        header.subtitle,
        ha="center",
        va="center",
        color="#c7d5cc",
        fontsize=SUBTITLE_SIZE,
        fontfamily=FONT_FAMILY,
    )
    if header.detail:
        ax_head.text(
            0.5,
            0.11,
            header.detail,
            ha="center",
            va="center",
            color="#c7d5cc",
            fontsize=SUBTITLE_SIZE,
            fontfamily=FONT_FAMILY,
        )
    if header.crest_slug:
        draw_crest(
            ax_head,
            slug=header.crest_slug,
            x=0.05,
            y=0.45,
            zoom=0.4,
            anio=header.crest_year,
        )
