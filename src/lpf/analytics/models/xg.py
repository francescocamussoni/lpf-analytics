"""Expected goals estimation strategies."""

from __future__ import annotations

import math
from typing import Protocol

import numpy as np
from sklearn.base import BaseEstimator

from lpf.analytics.models.canonical_event import CanonicalEvent

GOAL_X = 120.0
GOAL_Y = 40.0
GOAL_WIDTH = 8.0


class XGStrategy(Protocol):
    """Protocol for xG estimation strategies."""

    def predict(self, events: list[CanonicalEvent]) -> list[float]:
        """Return xG values for each event in ``events`` (shots only expected)."""


def _goal_angle(x: float, y: float) -> float:
    """Return the angle in radians subtended by the goal mouth from ``(x, y)``."""
    dx = max(GOAL_X - x, 0.05)
    dy = y - GOAL_Y
    numerator = dx * GOAL_WIDTH
    denominator = dx**2 + dy**2 - (GOAL_WIDTH / 2) ** 2
    angle = math.atan2(numerator, denominator)
    return angle + math.pi if angle < 0 else angle


def _shot_features(event: CanonicalEvent) -> tuple[float, float, int, int]:
    distance = math.hypot(event.x - GOAL_X, event.y - GOAL_Y)
    angle = _goal_angle(event.x, event.y)
    head = 1 if event.body_part == "head" else 0
    fast_break = 1 if event.fast_break else 0
    return distance, angle, head, fast_break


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
    """Wrap a fitted sklearn estimator for xG inference."""

    def __init__(self, model: BaseEstimator) -> None:
        self._model = model

    def predict(self, events: list[CanonicalEvent]) -> list[float]:
        shots = [e for e in events if e.type_name == "shot"]
        if not shots:
            return []

        features = np.array([_shot_features(s) for s in shots], dtype=float)
        proba = self._model.predict_proba(features)[:, 1]
        return [float(v) for v in proba]
