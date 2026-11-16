"""Unit tests for xG strategies."""

from __future__ import annotations

import pytest

from lpf.analytics.analysis.xg_model import (
    FEATURE_COLUMNS,
    _pipeline,
    annotate_shot_context,
    is_trainable_shot,
    shot_body_part,
    shot_feature_frame,
    shot_feature_row,
)
from lpf.analytics.data.opta.qualifiers import to_pitch_x, to_pitch_y
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.pitch import to_legacy
from lpf.analytics.models.xg import (
    ModelXGStrategy,
    goal_bearing_degrees,
    goal_opening_degrees,
    shot_distance_m,
)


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


def test_prediction_row_matches_training_row():
    event = _shot(
        x=108.0,
        y=40.0,
        body_part="foot",
        foot="left",
        shot_situation="penalty",
        last_action="pass",
        is_home=True,
    )
    row = shot_feature_row(event)
    frame = shot_feature_frame([event])
    assert list(frame.columns) == list(FEATURE_COLUMNS)
    assert frame.iloc[0].to_dict() == row
    assert row["situation"] == "penalty"
    assert row["body_part_detail"] == "left_foot"
    assert row["last_action"] == "pass"
    assert row["is_home"] == 1
    assert not is_trainable_shot(_shot(own_goal=True, outcome="own_goal"))
    assert not is_trainable_shot(_shot(located=False))


def test_opening_grows_when_the_shot_is_closer_and_central():
    close = goal_opening_degrees(100.0, 34.0)
    far = goal_opening_degrees(84.0, 34.0)
    wide = goal_opening_degrees(100.0, 10.0)
    assert close > far
    assert close > wide
    event = _shot(x=100.0, y=34.0)
    row = shot_feature_row(event)
    assert row["open_deg"] == pytest.approx(close)
    assert "angle_deg" not in row


def test_goal_bearing_is_zero_when_central_and_wide_at_the_goal_line():
    assert goal_bearing_degrees(94.5, 34.0) == pytest.approx(0.0)
    assert goal_bearing_degrees(105.0, 0.0) == pytest.approx(90.0, abs=0.05)
    assert shot_distance_m(94.5, 34.0) == pytest.approx(10.5)


def test_opta_point_keeps_metre_distance_and_legacy_frame():
    """Opta (80, 50) stays 21 m from goal, and the fallback still sees (96, 40)."""
    x, y = to_pitch_x(80.0), to_pitch_y(50.0)
    assert (x, y) == pytest.approx((84.0, 34.0))
    assert shot_distance_m(x, y) == pytest.approx(21.0)
    assert goal_bearing_degrees(x, y) == pytest.approx(0.0)
    assert to_legacy(x, y) == pytest.approx((96.0, 40.0))


def test_model_strategy_scores_each_input_event():
    goal = _shot(
        shot_situation="open_play",
        foot="right",
        last_action="pass",
        is_home=True,
        x=108.0,
        y=40.0,
    )
    miss = _shot(
        event_id="2",
        outcome="miss",
        raw_type_id=13,
        on_target=False,
        shot_situation="open_play",
        foot="left",
        last_action="cross",
        is_home=False,
        x=80.0,
        y=20.0,
    )
    frame = shot_feature_frame([goal] * 5 + [miss] * 5)
    model = _pipeline(0)
    model.fit(frame, [1] * 5 + [0] * 5)
    strategy = ModelXGStrategy(model)
    passer = _shot(event_id="3", type_name="pass", raw_type_id=1, outcome=None)
    values = strategy.predict([goal, passer, _shot(event_id="4", own_goal=True, outcome="own_goal"), miss])
    assert len(values) == 4
    assert values[1] == 0.0
    assert values[2] == 0.0
    direct = float(model.predict_proba(shot_feature_frame([goal]))[0, 1])
    assert values[0] == pytest.approx(direct)
    assert values[3] == pytest.approx(float(model.predict_proba(shot_feature_frame([miss]))[0, 1]))


def _event(**kwargs) -> CanonicalEvent:
    defaults = {
        "event_id": "1",
        "seq": 1,
        "period": 1,
        "minute": 10,
        "second": 0,
        "type_name": "pass",
        "raw_type_id": 1,
        "outcome": None,
        "team_id": "home",
        "player_id": "p1",
        "x": 80.0,
        "y": 40.0,
        "end_x": None,
        "end_y": None,
        "body_part": None,
        "fast_break": False,
        "on_target": None,
        "head_pass": False,
        "from_set_piece": False,
    }
    defaults.update(kwargs)
    return CanonicalEvent(**defaults)


def _context_shot(**kwargs) -> CanonicalEvent:
    values = {
        "type_name": "shot",
        "raw_type_id": 13,
        "outcome": "miss",
        "body_part": "foot",
        "on_target": False,
        "x": 108.0,
    }
    values.update(kwargs)
    return _event(**values)


def test_missing_home_still_records_last_action():
    events = [
        _event(event_id="pass", seq=1),
        _context_shot(event_id="shot", seq=2),
    ]
    shot = annotate_shot_context(events, None)[-1]
    assert shot.last_action == "pass"
    assert shot.is_home is None


def test_last_action_uses_previous_on_ball_event_and_skips_cards():
    events = [
        _event(event_id="pass", seq=1, cross=True),
        _event(event_id="card", seq=2, type_name="card", raw_type_id=17),
        _context_shot(event_id="shot", seq=3),
    ]
    annotated = annotate_shot_context(events, "home")
    shot = next(event for event in annotated if event.event_id == "shot")
    assert shot.last_action == "cross"
    assert shot.is_home is True


def test_last_action_pass_qualifier_priority_and_rebound():
    headed_cross = _event(event_id="pc", seq=1, cross=True, head_pass=True)
    through = _event(event_id="pt", seq=1, through_ball=True, head_pass=True)
    first = _context_shot(event_id="s1", seq=2)
    second = _context_shot(event_id="s2", seq=3, outcome="goal", raw_type_id=16)
    away = _context_shot(event_id="s3", seq=4, team_id="away", period=2)

    cross_shot = annotate_shot_context([headed_cross, first], "home")[-1]
    through_shot = annotate_shot_context([through, _context_shot(event_id="st", seq=2)], "home")[-1]
    rebound = annotate_shot_context([first, second], "home")[-1]
    new_period = annotate_shot_context([first, away], "home")[-1]

    assert cross_shot.last_action == "cross"
    assert through_shot.last_action == "head_pass"
    assert rebound.last_action == "rebound"
    assert new_period.last_action == "other"
    assert new_period.is_home is False


def test_shot_body_part_four_levels():
    assert shot_body_part(_context_shot(body_part="head")) == "head"
    assert shot_body_part(_context_shot(body_part="foot", foot="left")) == "left_foot"
    assert shot_body_part(_context_shot(body_part="foot", foot="right")) == "right_foot"
    assert shot_body_part(_context_shot(body_part="other")) == "other"
    assert shot_body_part(_context_shot(body_part="foot", foot=None)) == "other"
