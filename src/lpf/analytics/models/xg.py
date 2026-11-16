"""Expected goals estimation strategies."""

from __future__ import annotations

import math
from typing import Protocol

from sklearn.base import BaseEstimator

from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.pitch import (
    GOAL_X,
    GOAL_Y,
    LEGACY_GOAL_WIDTH,
    LEGACY_GOAL_X,
    LEGACY_GOAL_Y,
    to_legacy,
)


class XGStrategy(Protocol):
    """Protocol for xG estimation strategies."""

    def predict(self, events: list[CanonicalEvent]) -> list[float]:
        """Return one xG value per input event. Non-shots are 0."""


def _goal_angle(x: float, y: float) -> float:
    """Return the angle in radians subtended by the goal mouth from ``(x, y)``.

    ``x`` and ``y`` are in the legacy 120×80 frame the coefficients were fit on.
    """
    dx = max(LEGACY_GOAL_X - x, 0.05)
    dy = y - LEGACY_GOAL_Y
    numerator = dx * LEGACY_GOAL_WIDTH
    denominator = dx**2 + dy**2 - (LEGACY_GOAL_WIDTH / 2) ** 2
    angle = math.atan2(numerator, denominator)
    return angle + math.pi if angle < 0 else angle


def _shot_features(event: CanonicalEvent) -> tuple[float, float, int, int]:
    """Legacy-frame features. Coefficients stay on the 120×80 fit."""
    x, y = to_legacy(event.x, event.y)
    distance = math.hypot(x - LEGACY_GOAL_X, y - LEGACY_GOAL_Y)
    angle = _goal_angle(x, y)
    head = 1 if event.body_part == "head" else 0
    fast_break = 1 if event.fast_break else 0
    return distance, angle, head, fast_break


def shot_distance_m(x: float, y: float) -> float:
    """Euclidean distance in metres from ``(x, y)`` to the goal centre."""
    return math.hypot(x - GOAL_X, y - GOAL_Y)


GOAL_MOUTH_M = 7.32


def goal_opening_degrees(x: float, y: float) -> float:
    """Angle subtended by the goal mouth, in degrees.

    The mouth is 7.32 m wide. ``x`` and ``y`` are metres on the 105×68 pitch.
    A larger angle is a bigger-looking goal, not a wider bearing.
    """
    dx = max(GOAL_X - x, 0.05)
    dy = y - GOAL_Y
    angle = math.atan2(dx * GOAL_MOUTH_M, dx**2 + dy**2 - (GOAL_MOUTH_M / 2) ** 2)
    if angle < 0:
        angle += math.pi
    return math.degrees(angle)


def goal_bearing_degrees(x: float, y: float) -> float:
    """
    Bearing from the shot to the goal centre, in degrees.

    0° is straight in front of the goal; 90° is level with the goal line.
    This is not the angle subtended by the goal mouth (``_goal_angle``).
    ``x`` and ``y`` are already metres on the 105×68 pitch.
    """
    return math.degrees(math.atan2(abs(y - GOAL_Y), max(GOAL_X - x, 0.01)))


def _frame_for_model(model: BaseEstimator, shots: list[CanonicalEvent], frame):
    """Match a saved pipeline that still expects ``angle_deg``.

    Current training uses ``open_deg`` (goal-mouth opening). The model in
    ``xg.joblib`` was fit on ``angle_deg``, the bearing to the goal centre.
    """
    features = getattr(model, "named_steps", {}).get("features")
    expected = getattr(features, "feature_names_in_", None)
    if expected is None:
        return frame
    names = [str(name) for name in expected]
    if list(frame.columns) == names:
        return frame
    aligned = frame.copy()
    if "angle_deg" in names and "angle_deg" not in aligned.columns:
        aligned["angle_deg"] = [goal_bearing_degrees(event.x, event.y) for event in shots]
    if any(name not in aligned.columns for name in names):
        return frame
    return aligned.loc[:, names]


class ModelXGStrategy:
    """Wrap the fitted xG pipeline for inference."""

    def __init__(self, model: BaseEstimator) -> None:
        self._model = model

    def predict(self, events: list[CanonicalEvent]) -> list[float]:
        """Return one value per event. Own goals and non-shots are 0."""
        from lpf.analytics.analysis.xg_model import is_trainable_shot, shot_feature_frame

        values = [0.0] * len(events)
        shots = [event for event in events if is_trainable_shot(event)]
        if not shots:
            return values
        frame = _frame_for_model(self._model, shots, shot_feature_frame(shots))
        proba = self._model.predict_proba(frame)[:, 1]
        cursor = 0
        for index, event in enumerate(events):
            if is_trainable_shot(event):
                values[index] = float(proba[cursor])
                cursor += 1
        return values
