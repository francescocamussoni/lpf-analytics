"""Unit tests for ``is_heatmap_origin`` (T004)."""

from __future__ import annotations

from lpf.analytics.analysis.heatmap_passes import is_heatmap_origin
from lpf.analytics.analysis.passes import PassAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent

_CLUB = "team-home-fc"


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
        "team_id": _CLUB,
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


def test_open_play_located_origin_is_heatmap_origin() -> None:
    assert is_heatmap_origin(_pass(), _CLUB) is True


def test_failed_open_play_origin_is_heatmap_origin() -> None:
    assert is_heatmap_origin(_pass(outcome="fail"), _CLUB) is True


def test_set_piece_is_not_heatmap_origin() -> None:
    event = _pass(from_set_piece=True)
    assert PassAnalyzer.is_drawable_pass(event) is False
    assert is_heatmap_origin(event, _CLUB) is False


def test_unlocated_origin_is_not_heatmap_origin() -> None:
    assert is_heatmap_origin(_pass(located=False), _CLUB) is False


def test_rival_pass_is_not_heatmap_origin() -> None:
    assert is_heatmap_origin(_pass(team_id="team-away-fc"), _CLUB) is False


def test_origin_without_destination_is_heatmap_origin() -> None:
    event = _pass(end_x=None, end_y=None)
    assert PassAnalyzer.is_drawable_pass(event) is False
    assert is_heatmap_origin(event, _CLUB) is True
