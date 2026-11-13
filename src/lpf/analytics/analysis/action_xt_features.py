"""Feature builders for action-based expected threat.

Adaptation Notes
----------------
Pass type is exclusive: cross > through_ball > long_ball > simple. Carries
are their own type. Score state is per action for the chain owner.
Coordinates stay on the product 105×68 metre frame.
"""

from __future__ import annotations

import math
from typing import Literal

from lpf.analytics.models.action_xt import PASS_TYPE_PRIORITY
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH

PassType = Literal["cross", "through_ball", "long_ball", "simple", "carry"]
ScoreState = Literal["winning", "drawing", "losing"]

FEATURE_NAMES: tuple[str, ...] = (
    "x0",
    "y0",
    "x1",
    "y1",
    "c0",
    "c1",
    "dx",
    "dy",
    "distance",
    "is_cross",
    "is_through_ball",
    "is_long_ball",
    "is_simple",
    "is_carry",
    "head_pass",
    "is_foot",
    "is_head_body",
    "body_unknown",
    "score_winning",
    "score_drawing",
    "score_losing",
    "chain_length",
    "cum_dx",
    "prev_is_cross",
)


def pass_type_for_event(event: CanonicalEvent) -> PassType:
    """Return exclusive pass type for an open-play pass event."""
    if event.cross:
        return "cross"
    if event.through_ball:
        return "through_ball"
    if event.long_ball:
        return "long_ball"
    return "simple"


def score_state(goals_for: int, goals_against: int) -> ScoreState:
    """Map prior goals to winning / drawing / losing."""
    if goals_for > goals_against:
        return "winning"
    if goals_for < goals_against:
        return "losing"
    return "drawing"


def _c(y: float) -> float:
    return abs(y - PITCH_WIDTH / 2.0)


def action_feature_row(
    *,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    pass_type: PassType,
    event: CanonicalEvent | None,
    state: ScoreState,
    chain_length: int,
    cum_dx: float,
    prev_pass_type: PassType | None,
) -> dict[str, float]:
    """Build one numeric feature row aligned with ``FEATURE_NAMES``."""
    dx = x1 - x0
    dy = y1 - y0
    distance = math.hypot(dx, dy)
    head_pass = 1.0 if event is not None and event.head_pass else 0.0
    body = event.body_part if event is not None else None
    is_foot = 1.0 if body == "foot" or (event is not None and event.foot) else 0.0
    is_head_body = 1.0 if body == "head" else 0.0
    body_unknown = 1.0 if body is None and head_pass == 0.0 and is_foot == 0.0 else 0.0
    row = {
        "x0": float(x0),
        "y0": float(y0),
        "x1": float(x1),
        "y1": float(y1),
        "c0": _c(y0),
        "c1": _c(y1),
        "dx": float(dx),
        "dy": float(dy),
        "distance": float(distance),
        "is_cross": 1.0 if pass_type == "cross" else 0.0,
        "is_through_ball": 1.0 if pass_type == "through_ball" else 0.0,
        "is_long_ball": 1.0 if pass_type == "long_ball" else 0.0,
        "is_simple": 1.0 if pass_type == "simple" else 0.0,
        "is_carry": 1.0 if pass_type == "carry" else 0.0,
        "head_pass": head_pass,
        "is_foot": is_foot,
        "is_head_body": is_head_body,
        "body_unknown": body_unknown,
        "score_winning": 1.0 if state == "winning" else 0.0,
        "score_drawing": 1.0 if state == "drawing" else 0.0,
        "score_losing": 1.0 if state == "losing" else 0.0,
        "chain_length": float(chain_length),
        "cum_dx": float(cum_dx),
        "prev_is_cross": 1.0 if prev_pass_type == "cross" else 0.0,
    }
    return {name: row[name] for name in FEATURE_NAMES}


def end_coords(event: CanonicalEvent) -> tuple[float, float] | None:
    """Return end coordinates when both are finite and present."""
    if event.end_x is None or event.end_y is None:
        return None
    if not math.isfinite(event.end_x) or not math.isfinite(event.end_y):
        return None
    return float(event.end_x), float(event.end_y)


def clamp_attack_frame(x: float, y: float, *, flip: bool) -> tuple[float, float]:
    """Map to attack-right frame when ``flip`` (away attacking left in raw)."""
    if not flip:
        return x, y
    return PITCH_LENGTH - x, PITCH_WIDTH - y


__all__ = [
    "FEATURE_NAMES",
    "PASS_TYPE_PRIORITY",
    "PassType",
    "ScoreState",
    "action_feature_row",
    "clamp_attack_frame",
    "end_coords",
    "pass_type_for_event",
    "score_state",
]
