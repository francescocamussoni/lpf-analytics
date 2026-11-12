"""The Markov chain API is no longer part of the public surface."""

from __future__ import annotations

import pytest

from lpf import analytics
from lpf.analytics.models.xt import ThreatSurface


def test_retired_names_are_absent() -> None:
    for name in (
        "fit_xt_chain",
        "analyze_xt_player",
        "analyze_xt_ranking",
        "plot_xt_actions",
        "ThreatChain",
    ):
        assert name not in analytics.__all__
        assert not hasattr(analytics, name)


def test_version_two_json_is_not_a_surface() -> None:
    payload = {
        "version": 2,
        "xt": [0.0] * 192,
        "goal_probability": [1.0] * 192,
    }
    with pytest.raises(ValueError, match="version"):
        ThreatSurface.from_dict(payload)


def test_version_one_json_is_not_a_surface() -> None:
    payload = {
        "version": 1,
        "xt": [0.0] * 192,
        "g": [0.0] * 192,
        "A": [[0.0] * 192 for _ in range(192)],
        "xg_source": "fallback",
        "n_matches": 1,
        "n_actions": [0] * 192,
    }
    with pytest.raises(ValueError, match="version"):
        ThreatSurface.from_dict(payload)
