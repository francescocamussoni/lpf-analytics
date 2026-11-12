"""Shared 105×68 metre pitch for shot maps."""

from __future__ import annotations

from mplsoccer import Pitch

from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH


def make_pitch(*, line_zorder: float = 0.9) -> Pitch:
    """Return an ``mplsoccer.Pitch`` in the canonical metre frame (105×68).

    ``line_zorder`` stays under markers by default. A heatmap that paints the
    whole pitch passes a higher value so the area, circle and halfway line
    stay visible.
    """
    return Pitch(
        pitch_type="custom",
        pitch_length=PITCH_LENGTH,
        pitch_width=PITCH_WIDTH,
        pitch_color="#0e1117",
        line_color="#c7d5cc",
        linewidth=1.2,
        line_alpha=0.85,
        line_zorder=line_zorder,
        pad_top=0.5,
        pad_bottom=0.5,
        pad_left=8.0,
        pad_right=8.0,
        axis=False,
        label=False,
        tick=False,
        goal_type="box",
        spot_scale=0.004,
        stripe=False,
    )
