"""Canonical 105×68 metre pitch.

Opta percentages scale onto this rectangle. The 120×80 frame remains only so
the fallback xG logistic still sees the features its coefficients were fit on.
"""

from __future__ import annotations

PITCH_LENGTH = 105.0
PITCH_WIDTH = 68.0
GOAL_X = PITCH_LENGTH
GOAL_Y = PITCH_WIDTH / 2.0
CENTRE_X = PITCH_LENGTH / 2.0
CENTRE_Y = PITCH_WIDTH / 2.0
CENTRE_CIRCLE_RADIUS = 9.15

LEGACY_PITCH_LENGTH = 120.0
LEGACY_PITCH_WIDTH = 80.0
LEGACY_GOAL_X = LEGACY_PITCH_LENGTH
LEGACY_GOAL_Y = LEGACY_PITCH_WIDTH / 2.0
LEGACY_GOAL_WIDTH = 8.0

FINAL_THIRD_X = 80.0 * PITCH_LENGTH / LEGACY_PITCH_LENGTH
# Penalty box mplsoccer draws on this pitch. Distinct from the Opta-scaled BOX_*.
DRAWN_BOX_DEPTH = 16.5
BOX_X_MIN = 102.0 * PITCH_LENGTH / LEGACY_PITCH_LENGTH
BOX_Y_MIN = 18.0 * PITCH_WIDTH / LEGACY_PITCH_WIDTH
BOX_Y_MAX = 62.0 * PITCH_WIDTH / LEGACY_PITCH_WIDTH
PROGRESSIVE_THRESHOLD_M = 10.0 * PITCH_LENGTH / LEGACY_PITCH_LENGTH


def to_legacy(x: float, y: float) -> tuple[float, float]:
    """Map metres back onto the 120×80 frame used by the fallback xG."""
    return (
        x / PITCH_LENGTH * LEGACY_PITCH_LENGTH,
        y / PITCH_WIDTH * LEGACY_PITCH_WIDTH,
    )
