"""Unit tests for Pantuso segment weights."""

from __future__ import annotations

from datetime import date

import pytest

from lpf.analytics.analysis.plus_minus import RHO_2, RHO_3, RHO_4, segment_weight
from lpf.analytics.analysis.plus_minus_qp import goals_weight, time_weight


def test_rho_constants_match_pantuso():
    assert RHO_2 == 300.0
    assert RHO_3 == 300.0
    assert RHO_4 == 2.5


def test_duration_weight_is_quotient():
    assert segment_weight(90.0, 0, 0) == pytest.approx((90.0 + 300.0) / 300.0)


def test_decided_scoreline_weighs_less():
    open_game = segment_weight(10.0, 0, 1)
    decided = segment_weight(10.0, 2, 3)
    assert goals_weight(0, 1) == 1.0
    assert goals_weight(2, 3) == pytest.approx(1.0 / 2.5)
    assert decided == pytest.approx(open_game / 2.5)


def test_time_weight_discounts_older_matches():
    latest = date(2026, 4, 1)
    older = time_weight(date(2025, 4, 1), latest)
    assert older < 1.0
    assert time_weight(latest, latest) == pytest.approx(1.0)
