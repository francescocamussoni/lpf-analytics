"""Unit tests for the Pantuso quadratic program."""

from __future__ import annotations

from datetime import date

import pytest

from lpf.analytics.analysis.lineup import MatchSegment
from lpf.analytics.analysis.plus_minus_qp import (
    age_basis,
    dismissal_terms,
    fit_quadratic,
    rating_at,
    segment_lhs_terms,
    similar_players,
)


def _segment(
    *,
    match_id: str = "m1",
    kickoff: str = "2026-04-01",
    duration: float = 90.0,
    home: tuple[str, ...] = ("h1",),
    away: tuple[str, ...] = ("a1",),
    goal_diff: int = 0,
    g0: int = 0,
    g1: int = 0,
    home_reds: int = 0,
    away_reds: int = 0,
    start_s: float = 0.0,
) -> MatchSegment:
    return MatchSegment(
        match_id=match_id,
        kickoff_date=kickoff,
        home_team_id="home",
        away_team_id="away",
        start_s=start_s,
        end_s=start_s + duration * 60.0,
        duration_min=duration,
        home_player_ids=home,
        away_player_ids=away,
        goal_diff=goal_diff,
        g0=g0,
        g1=g1,
        weight=1.0,
        home_dismissals=home_reds,
        away_dismissals=away_reds,
    )


def test_age_basis_matches_paper_example():
    assert age_basis(25.4) == pytest.approx({25: 0.6, 26: 0.4})
    assert age_basis(16.0) == {16: 1.0}
    assert age_basis(42.0) == {42: 1.0}
    assert age_basis(None) == {}


def test_lhs_scales_by_duration_over_90():
    terms = segment_lhs_terms(_segment(duration=45.0), {})
    assert terms["p:h1"] == pytest.approx(0.5 * 11.0)
    assert terms["p:a1"] == pytest.approx(-0.5 * 11.0)
    assert terms["home"] == pytest.approx(0.5)


def test_ten_against_ten_has_no_red_dummy():
    assert dismissal_terms(1, 1) == {}
    terms = segment_lhs_terms(_segment(home_reds=1, away_reds=1), {})
    assert not any(key.startswith("red_") for key in terms)


def test_home_red_dummy_is_positive_on_homered():
    terms = segment_lhs_terms(_segment(duration=90.0, home_reds=2, away_reds=0), {})
    assert terms["red_home:2"] == pytest.approx(1.0)
    assert "red_away:2" not in terms


def test_no_birth_date_leaves_rating_equal_to_beta():
    solution = fit_quadratic(
        [_segment(goal_diff=1, g1=1)],
        lambda_=10.0,
        birth_dates={},
        evaluated_at=date(2026, 4, 1),
    )
    assert solution.ratings["h1"] == pytest.approx(solution.betas["h1"])
    assert solution.age_curve[25] == pytest.approx(0.0, abs=1e-6)


def test_large_lambda_shrinks_coefficients():
    solution = fit_quadratic(
        [_segment(goal_diff=1, g1=1)],
        lambda_=1e6,
        birth_dates={},
        evaluated_at=date(2026, 4, 1),
    )
    assert abs(solution.betas["h1"]) < 1e-3
    assert abs(solution.home_advantage) < 1e-3


def test_published_rating_adds_age_curve():
    born = date(2000, 8, 14)
    when = date(2026, 1, 8)
    curve = {25: 0.2, 26: -0.1}
    value = rating_at({"h1": 0.1}, curve, "h1", born, when)
    expected = 0.1
    for year, weight in age_basis((when - born).days / 365.2425).items():
        expected += weight * curve.get(year, 0.0)
    assert value == pytest.approx(expected)


def test_similar_players_rank_by_shared_minutes():
    segments = [
        _segment(home=("h1", "h2"), away=("a1",), duration=60.0),
        _segment(
            match_id="m2",
            kickoff="2026-04-08",
            home=("h1", "h3"),
            away=("a1",),
            duration=10.0,
            start_s=0.0,
        ),
    ]
    picked = similar_players(segments, max_n=1)
    assert picked["h1"][0][0] == "h2"
