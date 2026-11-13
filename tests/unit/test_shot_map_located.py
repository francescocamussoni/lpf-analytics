"""Translator ``located`` flag for shot-map fixtures (T012)."""

from __future__ import annotations

import json
from pathlib import Path

from lpf.analytics.data.loader import DataLoader
from lpf.analytics.data.opta.translator import OptaTranslator

_EVENTS = Path(__file__).resolve().parents[1] / "fixtures" / "events"
_COMPLETE = (
    _EVENTS
    / "2026"
    / "apertura"
    / "home-fc"
    / "away-fc"
    / "fecha-01"
    / "sm_complete.events.json"
)
_PARTIAL = (
    _EVENTS
    / "2026"
    / "apertura"
    / "home-fc"
    / "away-fc"
    / "fecha-01"
    / "sm_partial.events.json"
)


def _raw_shot(**overrides: object) -> dict:
    event: dict = {
        "event_id": "loc-1",
        "seq": 1,
        "period": 1,
        "minute": 1,
        "second": 0,
        "type_id": 13,
        "team_id": "t1",
        "player_id": "p1",
        "x": 80.0,
        "y": 40.0,
        "qualifiers": [],
    }
    event.update(overrides)
    return event


def test_shot_map_fixtures_declare_scores_and_coverage() -> None:
    complete = json.loads(_COMPLETE.read_text(encoding="utf-8"))
    partial = json.loads(_PARTIAL.read_text(encoding="utf-8"))

    assert complete["coverage"] == "complete"
    assert complete["score_home"] == 2
    assert complete["score_away"] == 1
    assert any(event.get("x") is None or event.get("y") is None for event in complete["events"])
    assert any(
        event.get("x") is not None and event.get("y") is not None and event["type_id"] in {13, 14, 15, 16}
        for event in complete["events"]
    )

    assert partial["coverage"] == "partial"
    assert partial["score_home"] is None
    assert partial["score_away"] is None
    assert partial["coverage_reason"]


def test_located_true_when_x_and_y_are_numeric() -> None:
    event = OptaTranslator().translate(_raw_shot())
    assert event.located is True


def test_origin_coordinates_are_still_located() -> None:
    event = OptaTranslator().translate(_raw_shot(x=0.0, y=0.0))
    assert event.located is True


def test_located_false_when_x_is_none() -> None:
    event = OptaTranslator().translate(_raw_shot(x=None, y=40.0))
    assert event.located is False
    assert event.x == 0.0


def test_located_false_when_y_is_none() -> None:
    event = OptaTranslator().translate(_raw_shot(x=80.0, y=None))
    assert event.located is False


def test_located_false_when_x_omitted() -> None:
    raw = _raw_shot()
    del raw["x"]
    event = OptaTranslator().translate(raw)
    assert event.located is False


def test_fixture_unlocated_shots_survive_loader() -> None:
    events = DataLoader.get_instance().load_match_file(_COMPLETE)
    by_id = {event.event_id: event for event in events}

    assert by_id["sm-goal-located"].located is True
    assert by_id["sm-miss-unlocated"].located is False
    assert by_id["sm-miss-unlocated"].type_name == "shot"

    partial = {event.event_id: event for event in DataLoader.get_instance().load_match_file(_PARTIAL)}
    assert partial["sm-partial-saved-located"].located is True
    assert partial["sm-partial-miss-unlocated"].located is False
