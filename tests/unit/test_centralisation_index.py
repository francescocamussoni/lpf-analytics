"""Freeman pass-volume centralisation (Soccermatics / n−1)."""

from __future__ import annotations

import pytest

from lpf.analytics.analysis.pass_network import centralisation_index


def test_one_passer_and_ten_silent_is_one() -> None:
    counts = [10] + [0] * 10
    assert centralisation_index(counts) == pytest.approx(1.0)


def test_equal_volumes_are_zero() -> None:
    assert centralisation_index([5, 5, 5]) == pytest.approx(0.0)


def test_uses_n_minus_one_not_a_fixed_ten() -> None:
    # peak 4, others 2 and 1 → 5 / (2 * 7)
    assert centralisation_index([4, 2, 1]) == pytest.approx(5 / 14)


def test_empty_or_single_player_is_zero() -> None:
    assert centralisation_index([]) == 0.0
    assert centralisation_index([8]) == 0.0
    assert centralisation_index([0, 0]) == 0.0
