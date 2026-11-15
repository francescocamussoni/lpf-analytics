"""Shared 105×68 metre pitch for shot maps."""

from __future__ import annotations

from mplsoccer import Pitch

from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH


def make_pitch(
    *,
    line_zorder: float = 0.9,
    pad_left: float = 8.0,
    pad_right: float = 8.0,
    pad_top: float = 0.5,
    pad_bottom: float = 0.5,
    line_alpha: float = 0.85,
) -> Pitch:
    """Return an ``mplsoccer.Pitch`` in the canonical metre frame (105×68).

    ``line_zorder`` stays under markers by default. A heatmap that paints the
    whole pitch passes a higher value so the area, circle and halfway line
    stay visible. Pads are metres of gutter around the 105×68 frame.
    """
    return Pitch(
        pitch_type="custom",
        pitch_length=PITCH_LENGTH,
        pitch_width=PITCH_WIDTH,
        pitch_color="#0e1117",
        line_color="#c7d5cc",
        linewidth=1.2,
        line_alpha=line_alpha,
        line_zorder=line_zorder,
        pad_top=pad_top,
        pad_bottom=pad_bottom,
        pad_left=pad_left,
        pad_right=pad_right,
        axis=False,
        label=False,
        tick=False,
        goal_type="box",
        spot_scale=0.004,
        stripe=False,
    )


def plot_x(x: float, *, venue: str) -> float:
    """Place an event on the full pitch: home attacks left, away attacks right.

    The canonical ``x`` is already in the attacking frame, in metres. Home is
    mirrored so that side attacks toward ``x=0``; away keeps ``x`` unchanged.
    """
    if venue == "home":
        return PITCH_LENGTH - x
    return x


def plot_y(y: float, *, venue: str) -> float:
    """Keep each flank on the same touchline after the ``x`` orientation.

    Canonical ``y`` has its origin at the top of the pitch. The canvas has
    ``y = 0`` at the bottom. The side attacking right (away) is mirrored
    (``PITCH_WIDTH - y``) so its left flank sits at the top. The side
    attacking left (home) keeps ``y``: once ``x`` is flipped, that left
    flank is already at the bottom.
    """
    if venue == "away":
        return PITCH_WIDTH - y
    return y
