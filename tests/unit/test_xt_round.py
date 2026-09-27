"""Bin index and published rounding for expected threat."""

from __future__ import annotations

from lpf.analytics.models.xt import bin_index, round_published


def test_bin_index_grid_and_clamps() -> None:
    assert bin_index(0.0, 0.0) == 0
    assert bin_index(7.5, 0.0) == 12
    assert bin_index(0.0, 80.0 / 12.0) == 1
    assert bin_index(120.0, 80.0) == 15 * 12 + 11
    assert bin_index(-1.0, 10.0) == bin_index(0.0, 10.0)
    assert bin_index(112.5, 40.0) // 12 == 15


def test_round_published_is_half_up_not_bankers() -> None:
    assert round_published(0.0005) == 0.001
    assert round_published(-0.0005) == -0.001
    assert round_published(0.0004) == 0.0
    assert round_published(1.2345) == 1.235
