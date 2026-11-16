"""Player action-xT map.

Wide pitch plus a right-hand column, the same card as the heatmap with a
panel. Cell wash is the club primary, points and arrows the secondary.
Does not write a PNG.
"""

from __future__ import annotations

from dataclasses import dataclass

from lpf.analytics.analysis.player_action_xt import cell_bounds
from lpf.analytics.data.team_colors import team_palette
from lpf.analytics.models.xt import format_published
from lpf.analytics.types import PlayerActionXTPlotResultDict, PlayerActionXTResultDict
from lpf.analytics.viz.chrome import attack_direction, league_line
from lpf.analytics.viz.crests import draw_crest
from lpf.analytics.viz.pitch import make_pitch, plot_y
from lpf.analytics.viz.pitch_card import PitchCard, ZoneTarget
from lpf.analytics.viz.pitch_layout import HeatmapPitchLayout
from lpf.analytics.viz.style import (
    FONT_FAMILY,
    FOOTER_SIZE,
    SUBTITLE_SIZE,
    TITLE_SIZE,
    XT_ZERO,
    format_fixture_line,
    jornada_label,
)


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
    result: PlayerActionXTResultDict
    fixture_line: str | None
    primary: str
    secondary: str


class ActionGrid:
    def __init__(self, data: _Draw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        from matplotlib.colors import to_rgb
        from matplotlib.patches import Rectangle

        ax = target.ax
        pitch = target.pitch
        primary = to_rgb(self.data.primary)
        cells = self.data.result["cells"]
        peak = max((cell["threat"] for cell in cells), default=0.0)
        for cell in cells:
            x0, y0, x1, y1 = cell_bounds(cell["cell_id"])
            origin = _canvas_rect(x0, y0, x1, y1)
            share = 0.0 if peak <= 0.0 else cell["threat"] / peak
            ax.add_patch(
                Rectangle(
                    (origin[0], origin[1]),
                    origin[2],
                    origin[3],
                    facecolor=(*primary, 0.08 + 0.55 * share),
                    edgecolor=(*primary, 0.55),
                    linewidth=0.6,
                    zorder=0.5,
                )
            )
            if cell["threat"] <= 0.0:
                continue
            cx, cy = _canvas_point((x0 + x1) / 2.0, (y0 + y1) / 2.0)
            ax.text(
                cx,
                cy,
                cell["threat_published"],
                ha="center",
                va="center",
                color="white",
                fontsize=SUBTITLE_SIZE,
                fontfamily=FONT_FAMILY,
                fontweight="bold",
                zorder=6,
            )
        points = self.data.result["points"]
        if points and pitch is not None:
            tournament = self.data.result["scope"] == "tournament"
            pitch.scatter(
                [point["x"] for point in points],
                [plot_y(point["y"], venue="away") for point in points],
                ax=ax,
                s=10 if tournament else 36,
                color=self.data.secondary,
                edgecolors=self.data.secondary,
                linewidths=0.4,
                zorder=7,
                alpha=0.4 if tournament else 0.95,
            )


class ActionTitle:
    def __init__(self, data: _Draw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        data = self.data
        has_fixture = data.fixture_line is not None
        ax.text(
            0.5,
            0.68 if has_fixture else 0.62,
            data.result["jugador_name"],
            ha="center",
            va="center",
            color="white",
            fontsize=TITLE_SIZE,
            fontfamily=FONT_FAMILY,
            fontweight="bold",
        )
        ax.text(
            0.5,
            0.36 if has_fixture else 0.28,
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
                0.12,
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
            x=0.05,
            y=0.45,
            zoom=0.4,
            anio=data.result["anio"],
        )


class ActionFoot:
    def __init__(self, data: _Draw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        attack_direction(ax, attacks_left=False)
        lines = _footer_lines(self.data.result)
        if len(lines) == 1:
            positions = (0.52,)
        else:
            positions = (0.58, 0.36)
        for text, y in zip(lines, positions, strict=True):
            ax.text(
                0.5,
                y,
                text,
                ha="center",
                va="center",
                color="white",
                fontsize=FOOTER_SIZE,
                fontfamily=FONT_FAMILY,
            )


class ActionColumn:
    def __init__(self, data: _Draw) -> None:
        self.data = data

    def render(self, target: ZoneTarget) -> None:
        ax = target.ax
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.axis("off")
        for index, highlight in enumerate(self.data.result["highlights"][:3]):
            pitch_bottom = 0.74 - index * 0.32
            inset = ax.inset_axes([0.02, pitch_bottom, 0.96, 0.24])
            pitch = make_pitch(
                pad_left=0.6,
                pad_right=0.6,
                pad_top=0.4,
                pad_bottom=0.4,
                line_zorder=1,
                line_alpha=0.85,
            )
            pitch.draw(ax=inset)
            pitch.arrows(
                highlight["x0"],
                plot_y(highlight["y0"], venue="away"),
                highlight["x1"],
                plot_y(highlight["y1"], venue="away"),
                ax=inset,
                color=self.data.secondary,
                width=2.2,
                headwidth=5,
                headlength=4,
                alpha=0.95,
                zorder=3,
            )
            ax.text(
                0.5,
                pitch_bottom - 0.02,
                f"{highlight['label']}   {highlight['threat_published']} xT",
                ha="center",
                va="top",
                color="white",
                fontsize=SUBTITLE_SIZE,
                fontfamily=FONT_FAMILY,
                clip_on=False,
            )


def _footer_lines(result: PlayerActionXTResultDict) -> list[str]:
    if result["scope"] != "tournament":
        return [f"{result['threat_published']} xT"]
    adjusted = result["threat_per_match_possession"]
    if adjusted is None:
        per_match = result["threat_per_match"]
        return [
            f"{result['threat_published']} xT  ·  {format_published(per_match)} xT/partido"
        ]
    share = result["possession"] or 0.0
    percent = round(share * 100)
    return [
        f"{result['threat_published']} xT  ·  {format_published(adjusted)} xT/partido",
        f"ajustado por posesión ({percent}%)",
    ]


def plot_player_action_xt(
    result: PlayerActionXTResultDict,
) -> PlayerActionXTPlotResultDict:
    """Draw one player's action xT. Does not write a PNG."""
    year = result["anio"]
    palette = team_palette(result["equipo"])
    fixture_line = None
    rival = result["rival"]
    fecha = result["fecha"]
    if result["scope"] == "match" and rival and fecha:
        fixture_line = format_fixture_line(
            _club_display(result["equipo"], year=year),
            _club_display(rival, year=year),
            jornada_label(fecha),
        )
    data = _Draw(
        result=result,
        fixture_line=fixture_line,
        primary=palette["primary"],
        secondary=palette["secondary"],
    )
    figure = (
        PitchCard(HeatmapPitchLayout(panel=True))
        .title(ActionTitle(data))
        .content(ActionGrid(data))
        .foot(ActionFoot(data))
        .panel(ActionColumn(data))
        .figure()
    )
    return {
        "figure": figure,
        "n_actions": result["n_actions"],
        "threat_published": result["threat_published"],
    }
