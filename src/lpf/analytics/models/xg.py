"""Expected goals estimation strategies."""

from __future__ import annotations

import math
from pathlib import Path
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


def saved_xg_model_path() -> Path:
    """Path of the packaged xG estimator (``xg_model.joblib`` next to this module)."""
    return Path(__file__).resolve().parent / "xg_model.joblib"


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


def goal_bearing_degrees(x: float, y: float) -> float:
    """
    Bearing from the shot to the goal centre, in degrees.

    0° is straight in front of the goal; 90° is level with the goal line.
    This is not the angle subtended by the goal mouth (``_goal_angle``).
    ``x`` and ``y`` are already metres on the 105×68 pitch.
    """
    return math.degrees(math.atan2(abs(y - GOAL_Y), max(GOAL_X - x, 0.01)))


#: Logistic coefficients fitted once on the 2025 Liga Profesional season
#: (24k attempts, 8.4% conversion). Ordered as in ``_shot_features``.
_FALLBACK_INTERCEPT = -1.2245
_FALLBACK_COEFS = (-0.09791, 1.68716, -1.29720, 0.39402)


class FallbackXGStrategy:
    """
    Distance + angle logistic fallback for xG estimation.

    Adaptation Notes
    ----------------
    Deterministic estimator used when no fitted model is supplied to
    ``analyze_shots``. Coefficients are pre-calibrated on Liga Profesional data so
    that season-level xG totals track actual goals, but this is NOT a
    substitute for the train/test-validated model from ``fit_xg_model()``.
    """

    def predict(self, events: list[CanonicalEvent]) -> list[float]:
        values: list[float] = []
        for event in events:
            if event.type_name != "shot" or event.own_goal:
                values.append(0.0)
                continue
            features = _shot_features(event)
            log_odds = _FALLBACK_INTERCEPT + sum(
                coef * value for coef, value in zip(_FALLBACK_COEFS, features, strict=True)
            )
            values.append(1.0 / (1.0 + math.exp(-log_odds)))
        return values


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
        proba = self._model.predict_proba(shot_feature_frame(shots))[:, 1]
        cursor = 0
        for index, event in enumerate(events):
            if is_trainable_shot(event):
                values[index] = float(proba[cursor])
                cursor += 1
        return values
