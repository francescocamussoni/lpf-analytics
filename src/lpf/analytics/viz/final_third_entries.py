"""Final-third entry figure.

Same pitch card as the shot map: ``StandardPitchLayout`` plus title, content,
foot and the two sidelines. Colours and type sizes come from ``style`` and
``chrome``. Does not write a PNG.
"""

from __future__ import annotations

from dataclasses import dataclass

from lpf.analytics.analysis.final_third_entries import zone_bounds
from lpf.analytics.data.team_colors import team_palette
from lpf.analytics.types import (
    FinalThirdEntriesPlotResultDict,
    FinalThirdEntriesResultDict,
)
from lpf.analytics.viz.chrome import attack_direction, league_line
from lpf.analytics.viz.crests import draw_crest
from lpf.analytics.viz.pitch import plot_y
from lpf.analytics.viz.pitch_card import PitchCard, ZoneTarget
from lpf.analytics.viz.pitch_layout import StandardPitchLayout
from lpf.analytics.viz.style import (
    FONT_FAMILY,
    FOOTER_SIZE,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    XT_ZERO,
    format_fixture_line,
    jornada_label,
)

_LADO_TITLE = {"favor": "a favor", "contra": "en contra"}


def _canvas_rect(
    x0: float, y0: float, x1: float, y1: float
) -> tuple[float, float, float, float]:
    """Map a top-origin rectangle onto the pitch axes (y = 0 at the bottom)."""
    bottom = plot_y(y1, venue="away")
    return x0, bottom, x1 - x0, y1 - y0


def _canvas_point(x: float, y: float) -> tuple[float, float]:
    return x, plot_y(y, venue="away")


def _club_display(slug: str, *, year: int | None) -> str:
    from lpf.analytics.data.team_registry import TeamRegistry

    return TeamRegistry.get_instance().display_name_for_slug(slug, year)


@dataclass
class _Draw:
    result: FinalThirdEntriesResultDict
    club_name: str
    fixture_line: str | None
    primary: str
    secondary: str


class EntryMarks:
    def __init__(self, data: _Draw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        from matplotlib.colors import to_rgb
        from matplotlib.patches import Rectangle

        ax = target.ax
        pitch = target.pitch
        primary = to_rgb(self.data.primary)
        zones = self.data.result["zones"]
        peak = max((zone["xg_sum"] for zone in zones), default=0.0)
        for zone in zones:
            x0, y0, x1, y1 = zone_bounds(zone["zone_id"])
            origin = _canvas_rect(x0, y0, x1, y1)
            share = 0.0 if peak <= 0.0 else zone["xg_sum"] / peak
            ax.add_patch(
                Rectangle(
                    (origin[0], origin[1]),
                    origin[2],
                    origin[3],
                    facecolor=(*primary, 0.08 + 0.42 * share),
                    edgecolor=(*primary, 0.7),
                    linewidth=0.8,
                    zorder=0.5,
                )
            )
        entries = self.data.result["entries"]
        if entries and pitch is not None:
            pitch.arrows(
                [entry["x0"] for entry in entries],
                [plot_y(entry["y0"], venue="away") for entry in entries],
                [entry["x1"] for entry in entries],
                [plot_y(entry["y1"], venue="away") for entry in entries],
                ax=ax,
                color=self.data.secondary,
                width=1.2,
                headwidth=6,
                headlength=4,
                alpha=0.75,
                zorder=3,
            )
        goals = [entry for entry in entries if entry["goal"]]
        if goals and pitch is not None:
            pitch.scatter(
                [entry["x1"] for entry in goals],
                [plot_y(entry["y1"], venue="away") for entry in goals],
                ax=ax,
                marker="*",
                s=160,
                color="white",
                edgecolors="white",
                linewidths=0.6,
                zorder=5,
            )
        for zone in zones:
            if zone["count"] <= 0:
                continue
            x0, y0, x1, y1 = zone_bounds(zone["zone_id"])
            cx, cy = _canvas_point((x0 + x1) / 2.0, (y0 + y1) / 2.0)
            ax.text(
                cx,
                cy,
                f"{zone['xg_published']} xG",
                ha="center",
                va="center",
                color="white",
                fontsize=SUBTITLE_SIZE,
                fontfamily=FONT_FAMILY,
                fontweight="bold",
                zorder=4,
            )


class EntryTitle:
    def __init__(self, data: _Draw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        lado = _LADO_TITLE[data.result["lado"]]
        has_fixture = data.fixture_line is not None
        ax.text(
            0.5,
            0.74 if has_fixture else 0.72,
            data.club_name,
            ha="center",
            va="center",
            color="white",
            fontsize=TITLE_SIZE,
            fontfamily=FONT_FAMILY,
            fontweight="bold",
        )
        ax.text(
            0.5,
            0.48 if has_fixture else 0.40,
            f"Entradas al último tercio, {lado}",
            ha="center",
            va="center",
            color=XT_ZERO,
            fontsize=SUBTITLE_SIZE,
            fontfamily=FONT_FAMILY,
        )
        ax.text(
            0.5,
            0.28 if has_fixture else 0.16,
            league_line(data.result["anio"]),
            ha="center",
            va="center",
            color=XT_ZERO,
            fontsize=SUBTITLE_SIZE,
            fontfamily=FONT_FAMILY,
        )
        if data.fixture_line is not None:
            ax.text(
                0.5,
                0.08,
                data.fixture_line,
                ha="center",
                va="center",
                color=XT_ZERO,
                fontsize=SUBTITLE_SIZE,
                fontfamily=FONT_FAMILY,
            )
        draw_crest(
            ax,
            slug=data.result["equipo"],
            x=0.08,
            y=0.45,
            zoom=0.4,
            anio=data.result["anio"],
        )


class EntryFoot:
    def __init__(self, data: _Draw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        result = self.data.result
        attack_direction(ax, attacks_left=False)
        ax.text(
            0.5,
            0.48,
            f"{result['n_entries']} entradas  ·  {result['xg_published']} xG",
            ha="center",
            va="center",
            color="white",
            fontsize=FOOTER_SIZE,
            fontfamily=FONT_FAMILY,
        )
        ax.text(
            0.5,
            0.18,
            "Estrella: gol de esa entrada",
            ha="center",
            va="center",
            color="white",
            fontsize=FOOTER_SIZE,
            fontfamily=FONT_FAMILY,
        )


def plot_final_third_entries(
    result: FinalThirdEntriesResultDict,
) -> FinalThirdEntriesPlotResultDict:
    """Draw one side's final-third entries. Does not write a PNG."""
    year = result["anio"]
    palette = team_palette(result["equipo"])
    club_name = _club_display(result["equipo"], year=year)
    rival = result["rival"]
    fecha = result["fecha"]
    fixture_line = None
    if rival and fecha:
        fixture_line = format_fixture_line(
            club_name,
            _club_display(rival, year=year),
            jornada_label(fecha),
        )
    data = _Draw(
        result=result,
        club_name=club_name,
        fixture_line=fixture_line,
        primary=palette["primary"],
        secondary=palette["secondary"],
    )
    figure = (
        PitchCard(StandardPitchLayout())
        .title(EntryTitle(data))
        .content(EntryMarks(data))
        .foot(EntryFoot(data))
        .figure()
    )
    return {
        "figure": figure,
        "n_entries": result["n_entries"],
        "xg_published": result["xg_published"],
    }
