"""Three pitch-card layouts. Each one builds axes and reports its gutter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from matplotlib.figure import Figure

from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH
from lpf.analytics.viz.pitch import make_pitch
from lpf.analytics.viz.style import PITCH_BACKGROUND


@dataclass(frozen=True)
class Gutter:
    left_x: float
    right_x: float
    y: float
    left_rotation: float = 90
    right_rotation: float = 270


@dataclass
class PitchFrame:
    figure: Figure
    ax_head: Any
    ax_pitch: Any
    ax_foot: Any
    pitch: Any
    ax_panel: Any | None
    gutter: Gutter | None


def _style_band(ax: Any) -> None:
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.set_facecolor(PITCH_BACKGROUND)


def _three_band_figure(
    *,
    figsize: tuple[float, float],
    panel: bool,
    wspace: float,
) -> tuple[Figure, Any, Any, Any, Any | None]:
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    height_ratios = [0.2, 1.0, 0.36]
    fig = plt.figure(figsize=figsize, facecolor=PITCH_BACKGROUND)
    if not panel:
        grid = GridSpec(3, 1, height_ratios=height_ratios, hspace=0.06, figure=fig)
        ax_head = fig.add_subplot(grid[0])
        ax_pitch = fig.add_subplot(grid[1])
        ax_foot = fig.add_subplot(grid[2])
        ax_panel = None
    else:
        grid = GridSpec(
            3,
            2,
            height_ratios=height_ratios,
            width_ratios=[3.55, 1.0],
            hspace=0.06,
            wspace=wspace,
            figure=fig,
        )
        ax_head = fig.add_subplot(grid[0, 0])
        ax_pitch = fig.add_subplot(grid[1, 0])
        ax_panel = fig.add_subplot(grid[1, 1])
        ax_foot = fig.add_subplot(grid[2, 0])
        ax_panel.set_facecolor(PITCH_BACKGROUND)
    for ax in (ax_head, ax_foot):
        _style_band(ax)
    return fig, ax_head, ax_pitch, ax_foot, ax_panel


def _gutter_from_pad(pad_left: float, pad_right: float) -> Gutter:
    return Gutter(
        left_x=-(pad_left - 0.5),
        right_x=PITCH_LENGTH + (pad_right - 0.5),
        y=PITCH_WIDTH / 2.0,
    )


class StandardPitchLayout:
    def build(self) -> PitchFrame:
        fig, ax_head, ax_pitch, ax_foot, ax_panel = _three_band_figure(
            figsize=(10.5, 9.5),
            panel=False,
            wspace=0.0,
        )
        pitch = make_pitch(
            pad_left=8.0,
            pad_right=8.0,
            pad_top=0.5,
            pad_bottom=0.5,
            line_zorder=0.9,
            line_alpha=0.85,
        )
        pitch.draw(ax=ax_pitch)
        return PitchFrame(
            figure=fig,
            ax_head=ax_head,
            ax_pitch=ax_pitch,
            ax_foot=ax_foot,
            pitch=pitch,
            ax_panel=ax_panel,
            gutter=_gutter_from_pad(8.0, 8.0),
        )


class HeatmapPitchLayout:
    def __init__(self, panel: bool = False) -> None:
        self.panel = panel

    def build(self) -> PitchFrame:
        figsize = (13.8, 9.5) if self.panel else (10.5, 9.5)
        fig, ax_head, ax_pitch, ax_foot, ax_panel = _three_band_figure(
            figsize=figsize,
            panel=self.panel,
            wspace=0.06,
        )
        pitch = make_pitch(
            pad_left=18.0,
            pad_right=14.0,
            pad_top=0.5,
            pad_bottom=0.5,
            line_zorder=5,
            line_alpha=0.95,
        )
        pitch.draw(ax=ax_pitch)
        return PitchFrame(
            figure=fig,
            ax_head=ax_head,
            ax_pitch=ax_pitch,
            ax_foot=ax_foot,
            pitch=pitch,
            ax_panel=ax_panel,
            gutter=Gutter(-7.5, 112.5, 34.0),
        )


class ChainPitchLayout:
    def build(self) -> PitchFrame:
        import matplotlib.pyplot as plt
        from matplotlib.gridspec import GridSpec

        fig = plt.figure(figsize=(12.5, 7.8), facecolor=PITCH_BACKGROUND)
        outer = GridSpec(
            3,
            1,
            height_ratios=[0.16, 1.0, 0.12],
            hspace=0.02,
            figure=fig,
            left=0.02,
            right=0.98,
            top=0.97,
            bottom=0.03,
        )
        cols = {"width_ratios": [3.1, 1.0], "wspace": 0.03}
        top = outer[0].subgridspec(1, 2, **cols)
        mid = outer[1].subgridspec(1, 2, **cols)
        bot = outer[2].subgridspec(1, 2, **cols)
        ax_head = fig.add_subplot(top[0, 0])
        ax_pitch = fig.add_subplot(mid[0, 0])
        ax_panel = fig.add_subplot(mid[0, 1])
        ax_foot = fig.add_subplot(bot[0, 0])
        for ax in (ax_head, ax_panel, ax_foot):
            _style_band(ax)
        pitch = make_pitch(
            pad_left=1.0,
            pad_right=1.0,
            pad_top=0.3,
            pad_bottom=0.3,
            line_zorder=2,
            line_alpha=0.85,
        )
        pitch.draw(ax=ax_pitch)
        return PitchFrame(
            figure=fig,
            ax_head=ax_head,
            ax_pitch=ax_pitch,
            ax_foot=ax_foot,
            pitch=pitch,
            ax_panel=ax_panel,
            gutter=None,
        )
