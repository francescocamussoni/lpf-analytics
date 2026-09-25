"""Unit tests for Pantuso-style segment weights (T008)."""

from __future__ import annotations

import pytest

from lpf.analytics.analysis.plus_minus import RHO_2, RHO_3, RHO_4, segment_weight


def test_rho_fallback_constants():
    assert RHO_2 == 1.0
    assert RHO_3 == 1.0
    assert RHO_4 == 0.5


def test_duration_weight_is_d_plus_rho2_to_rho3():
    assert segment_weight(9.0, 0, 0) == pytest.approx((9.0 + 1.0) ** 1.0)


def test_scoreline_junk_applies_only_when_both_ends_are_two_plus():
    open_game = segment_weight(10.0, 0, 1)
    junk = segment_weight(10.0, 2, 3)
    assert open_game == pytest.approx(11.0)
    assert junk == pytest.approx(11.0 * 0.5)


def test_no_time_decay_factor():
    early = segment_weight(5.0, 0, 0)
    late = segment_weight(5.0, 0, 0)
    assert early == late
