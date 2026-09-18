"""Shared StatsBomb 120×80 pitch for shot maps."""

from __future__ import annotations

from mplsoccer import Pitch


def make_pitch() -> Pitch:
    """Return an ``mplsoccer.Pitch`` in StatsBomb space (120×80)."""
    return Pitch(
        pitch_type="statsbomb",
        pitch_color="#0e1117",
        line_color="#c7d5cc",
        linewidth=1.2,
        line_alpha=0.85,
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
