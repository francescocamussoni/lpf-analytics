"""Drawable open-play pass helper (T005)."""

from __future__ import annotations

from lpf.analytics.analysis.passes import PassAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent


def _pass(**overrides: object) -> CanonicalEvent:
    values: dict = {
        "event_id": "1",
        "seq": 1,
        "period": 1,
        "minute": 10,
        "second": 0,
        "type_name": "pass",
        "raw_type_id": 1,
        "outcome": "success",
        "team_id": "t1",
        "player_id": "p1",
        "x": 40.0,
        "y": 40.0,
        "end_x": 80.0,
        "end_y": 40.0,
        "body_part": None,
        "fast_break": False,
        "on_target": None,
        "head_pass": False,
        "from_set_piece": False,
        "located": True,
    }
    values.update(overrides)
    return CanonicalEvent(**values)


def test_open_play_located_pass_is_drawable() -> None:
    assert PassAnalyzer.is_drawable_pass(_pass()) is True


def test_set_piece_pass_is_not_drawable() -> None:
    assert PassAnalyzer.is_drawable_pass(_pass(from_set_piece=True)) is False


def test_missing_end_is_not_drawable() -> None:
    assert PassAnalyzer.is_drawable_pass(_pass(end_x=None, end_y=None)) is False


def test_unlocated_origin_is_not_drawable() -> None:
    assert PassAnalyzer.is_drawable_pass(_pass(located=False)) is False


def test_non_pass_is_not_drawable() -> None:
    assert PassAnalyzer.is_drawable_pass(_pass(type_name="shot")) is False
