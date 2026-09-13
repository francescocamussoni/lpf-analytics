"""Unit tests for xG strategies."""

from __future__ import annotations

import numpy as np
from sklearn.linear_model import LogisticRegression

from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xg import FallbackXGStrategy, ModelXGStrategy


def _shot(**kwargs) -> CanonicalEvent:
    defaults = {
        "event_id": "1",
        "seq": 1,
        "period": 1,
        "minute": 10,
        "second": 0,
        "type_name": "shot",
        "raw_type_id": 16,
        "outcome": "goal",
        "team_id": "t1",
        "player_id": "p1",
        "x": 110.0,
        "y": 40.0,
        "end_x": None,
        "end_y": None,
        "body_part": "foot",
        "fast_break": False,
        "on_target": True,
        "head_pass": False,
        "from_set_piece": False,
    }
    defaults.update(kwargs)
    return CanonicalEvent(**defaults)  # type: ignore[arg-type]


def test_fallback_returns_values_in_range():
    strategy = FallbackXGStrategy()
    values = strategy.predict([_shot(), _shot(x=50.0, y=50.0)])
    assert len(values) == 2
    assert all(0.0 <= v <= 1.0 for v in values)


def test_fallback_reproducibility():
    strategy = FallbackXGStrategy()
    event = _shot()
    assert strategy.predict([event]) == strategy.predict([event])


def test_model_strategy_delegates_to_estimator():
    model = LogisticRegression()
    X = np.array([[10.0, 0.5, 0, 0], [30.0, 0.2, 1, 1]])
    y = np.array([1, 0])
    model.fit(X, y)
    strategy = ModelXGStrategy(model)
    values = strategy.predict([_shot(), _shot(x=50.0, y=50.0, body_part="head", fast_break=True)])
    assert len(values) == 2
    assert all(0.0 <= v <= 1.0 for v in values)
