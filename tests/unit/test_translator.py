"""Unit tests for Opta translation layer."""

from __future__ import annotations

import logging

import pytest

from lpf.analytics.data.opta.translator import OptaTranslator


@pytest.fixture
def translator() -> OptaTranslator:
    return OptaTranslator()


def test_pass_type_mapping(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "1",
            "seq": 1,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 1,
            "team_id": "t1",
            "player_id": "p1",
            "x": 50.0,
            "y": 50.0,
            "qualifiers": [],
            "raw": {"outcome": 1},
        }
    )
    assert event.type_name == "pass"


def test_goal_shot_mapping(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "2",
            "seq": 2,
            "period": 1,
            "minute": 10,
            "second": 0,
            "type_id": 16,
            "team_id": "t1",
            "player_id": "p1",
            "x": 90.0,
            "y": 50.0,
            "qualifiers": [],
        }
    )
    assert event.type_name == "shot"
    assert event.outcome == "goal"


def test_unknown_type_id_warns(translator: OptaTranslator, caplog):
    caplog.set_level(logging.WARNING)
    event = translator.translate(
        {
            "event_id": "3",
            "seq": 3,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 9999,
            "team_id": "t1",
            "player_id": None,
            "x": 0.0,
            "y": 0.0,
            "qualifiers": [],
        }
    )
    assert event.type_name == "unknown"
    assert "Unknown Opta type_id=9999" in caplog.text


def test_coordinate_normalisation(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "4",
            "seq": 4,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 1,
            "team_id": "t1",
            "player_id": "p1",
            "x": 50.0,
            "y": 50.0,
            "qualifiers": [],
        }
    )
    assert event.x == 52.5
    assert event.y == 34.0


@pytest.mark.parametrize(
    ("opta_y", "expected_y"),
    [(0.0, 68.0), (25.0, 51.0), (75.0, 17.0), (100.0, 0.0)],
)
def test_y_axis_is_flipped(
    translator: OptaTranslator, opta_y: float, expected_y: float
):
    """Opta's origin is bottom-left and the metre frame's is top-left, so y inverts."""
    event = translator.translate(
        {
            "event_id": "4b",
            "seq": 4,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 1,
            "team_id": "t1",
            "player_id": "p1",
            "x": 50.0,
            "y": opta_y,
            "qualifiers": [],
        }
    )
    assert event.y == pytest.approx(expected_y)


def test_fast_break_flag(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "5",
            "seq": 5,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 16,
            "team_id": "t1",
            "player_id": "p1",
            "x": 90.0,
            "y": 50.0,
            "qualifiers": [{"qualifierId": 23, "value": None}],
        }
    )
    assert event.fast_break is True


def test_body_part_head(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "6",
            "seq": 6,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 15,
            "team_id": "t1",
            "player_id": "p1",
            "x": 85.0,
            "y": 50.0,
            "qualifiers": [{"qualifierId": 15, "value": None}],
        }
    )
    assert event.body_part == "head"


def test_end_coordinates_from_qualifiers(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "7",
            "seq": 7,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 1,
            "team_id": "t1",
            "player_id": "p1",
            "x": 45.0,
            "y": 50.0,
            "qualifiers": [
                {"qualifierId": 140, "value": "60.0"},
                {"qualifierId": 141, "value": "55.0"},
            ],
        }
    )
    assert event.end_x == pytest.approx(63.0)
    assert event.end_y == pytest.approx(30.6)


def test_attempt_type_ids_map_to_shot(translator: OptaTranslator):
    outcomes = {}
    for type_id in (13, 14, 15, 16):
        event = translator.translate(
            {
                "event_id": f"attempt-{type_id}",
                "seq": type_id,
                "period": 1,
                "minute": 1,
                "second": 0,
                "type_id": type_id,
                "team_id": "t1",
                "player_id": "p1",
                "x": 88.0,
                "y": 50.0,
                "qualifiers": [],
            }
        )
        assert event.type_name == "shot"
        outcomes[type_id] = event.outcome

    assert outcomes == {13: "miss", 14: "post", 15: "saved", 16: "goal"}


def test_blocked_attempt_is_not_on_target(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "8",
            "seq": 8,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 15,
            "team_id": "t1",
            "player_id": "p1",
            "x": 88.0,
            "y": 50.0,
            "qualifiers": [{"qualifierId": 82, "value": None}],
        }
    )
    assert event.outcome == "blocked"
    assert event.on_target is False


def test_own_goal_is_flagged(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "9",
            "seq": 9,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 16,
            "team_id": "t1",
            "player_id": "p1",
            "x": 2.0,
            "y": 50.0,
            "qualifiers": [{"qualifierId": 28, "value": None}],
        }
    )
    assert event.own_goal is True
    assert event.outcome == "own_goal"
    assert event.on_target is False


def test_keeper_save_is_not_a_shot(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "10",
            "seq": 10,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 10,
            "team_id": "t1",
            "player_id": "gk1",
            "x": 3.0,
            "y": 50.0,
            "qualifiers": [],
            "raw": {"outcome": 1},
        }
    )
    assert event.type_name == "keeper_save"


def _pass_payload(*, event_id: str, qualifiers: list[dict]) -> dict:
    return {
        "event_id": event_id,
        "seq": 1,
        "period": 1,
        "minute": 1,
        "second": 0,
        "type_id": 1,
        "team_id": "t1",
        "player_id": "p1",
        "x": 50.0,
        "y": 50.0,
        "qualifiers": qualifiers,
        "raw": {"outcome": 1},
    }


@pytest.mark.parametrize(
    ("qualifier_id", "label"),
    [
        (107, "throw_in"),
        (26, "direct_free_kick"),
        (5, "free_kick_taken"),
        (6, "corner_taken"),
    ],
)
def test_restart_qualifiers_set_from_set_piece(
    translator: OptaTranslator, qualifier_id: int, label: str
):
    event = translator.translate(
        _pass_payload(
            event_id=label,
            qualifiers=[{"qualifierId": qualifier_id, "value": None}],
        )
    )
    assert event.from_set_piece is True


def test_open_play_pass_is_not_from_set_piece(translator: OptaTranslator):
    event = translator.translate(_pass_payload(event_id="open", qualifiers=[]))
    assert event.from_set_piece is False


_XI_IDS = tuple(f"p{i:02d}" for i in range(1, 12))


def _team_setup_payload(*, value: str) -> dict:
    return {
        "event_id": "setup",
        "seq": 0,
        "period": 1,
        "minute": 0,
        "second": 0,
        "type_id": 34,
        "team_id": "t1",
        "player_id": None,
        "x": 0.0,
        "y": 0.0,
        "qualifiers": [{"qualifierId": 30, "value": value}],
    }


def test_team_setup_maps_eleven_unique_involved_player_ids(translator: OptaTranslator):
    event = translator.translate(
        _team_setup_payload(value=", ".join(_XI_IDS)),
    )
    assert event.type_name == "team_setup"
    assert event.involved_player_ids == _XI_IDS
    assert len(event.involved_player_ids) == 11
    assert len(set(event.involved_player_ids)) == 11


def test_team_setup_dedupes_involved_player_ids_preserving_order(
    translator: OptaTranslator,
):
    event = translator.translate(
        _team_setup_payload(value="p01, p02, p01, p03"),
    )
    assert event.involved_player_ids == ("p01", "p02", "p03")


def test_team_setup_keeps_starters_when_qualifier_131_marks_bench(
    translator: OptaTranslator,
):
    squad = [f"s{i:02d}" for i in range(1, 24)]
    slots = [str(i) for i in range(1, 12)] + ["0"] * 12
    payload = _team_setup_payload(value=", ".join(squad))
    payload["qualifiers"].append(
        {"qualifierId": 131, "value": ", ".join(slots)},
    )
    event = translator.translate(payload)
    assert event.involved_player_ids == tuple(squad[:11])
    assert len(event.involved_player_ids) == 11


def test_pass_with_qualifier_30_keeps_empty_involved_player_ids(
    translator: OptaTranslator,
):
    event = translator.translate(
        _pass_payload(
            event_id="qid30",
            qualifiers=[{"qualifierId": 30, "value": ", ".join(_XI_IDS)}],
        )
    )
    assert event.type_name == "pass"
    assert event.involved_player_ids == ()


def test_pass_flags_from_qualifiers(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "radar-q",
            "seq": 1,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 1,
            "team_id": "t1",
            "player_id": "p1",
            "x": 50.0,
            "y": 50.0,
            "qualifiers": [
                {"qualifierId": 1},
                {"qualifierId": 2},
                {"qualifierId": 4},
                {"qualifierId": 210},
                {"qualifierId": 154},
                {"qualifierId": 55, "value": "99"},
            ],
            "raw": {"outcome": 1},
        }
    )
    assert event.long_ball is True
    assert event.cross is True
    assert event.through_ball is True
    assert event.assist is True
    assert event.intentional_assist is True
    assert event.related_event_id == "99"


def test_card_colour_from_opta_qualifiers(translator: OptaTranslator):
    red = translator.translate(
        {
            "event_id": "card-red",
            "seq": 1,
            "period": 1,
            "minute": 40,
            "second": 0,
            "type_id": 17,
            "team_id": "t1",
            "player_id": "p1",
            "x": 50.0,
            "y": 50.0,
            "qualifiers": [{"qualifierId": 33}],
        }
    )
    second_yellow = translator.translate(
        {
            "event_id": "card-2y",
            "seq": 2,
            "period": 1,
            "minute": 70,
            "second": 0,
            "type_id": 17,
            "team_id": "t1",
            "player_id": "p2",
            "x": 50.0,
            "y": 50.0,
            "qualifiers": [{"qualifierId": 31}, {"qualifierId": 32}],
        }
    )
    assert red.type_name == "card"
    assert red.card == "red"
    assert second_yellow.card == "second_yellow"


def _shot_raw(**overrides):
    raw = {
        "event_id": "shot-1",
        "seq": 1,
        "period": 1,
        "minute": 12,
        "second": 0,
        "type_id": 13,
        "team_id": "t1",
        "player_id": "p1",
        "x": 88.0,
        "y": 50.0,
        "qualifiers": [],
    }
    raw.update(overrides)
    return raw


def test_left_foot_keeps_body_part_foot(translator: OptaTranslator):
    event = translator.translate(_shot_raw(qualifiers=[{"qualifierId": 72, "value": None}]))
    assert event.body_part == "foot"
    assert event.foot == "left"
    assert event.shot_situation == "open_play"


def test_shot_situation_priority_is_penalty(translator: OptaTranslator):
    event = translator.translate(
        _shot_raw(
            qualifiers=[
                {"qualifierId": 9, "value": None},
                {"qualifierId": 24, "value": None},
                {"qualifierId": 20, "value": None},
            ]
        )
    )
    assert event.shot_situation == "penalty"
    assert event.is_penalty is True
    assert event.body_part == "foot"
    assert event.foot == "right"
    assert event.from_set_piece is True


def test_direct_free_kick_and_corner_and_fast_break(translator: OptaTranslator):
    direct = translator.translate(_shot_raw(qualifiers=[{"qualifierId": 26, "value": None}]))
    corner = translator.translate(_shot_raw(qualifiers=[{"qualifierId": 25, "value": None}]))
    fast = translator.translate(
        _shot_raw(qualifiers=[{"qualifierId": 23, "value": None}, {"qualifierId": 15}])
    )
    assert direct.shot_situation == "direct_free_kick"
    assert direct.from_set_piece is True
    assert corner.shot_situation == "from_corner"
    assert fast.shot_situation == "fast_break"
    assert fast.fast_break is True
    assert fast.body_part == "head"


def test_pass_has_no_shot_situation(translator: OptaTranslator):
    event = translator.translate(
        {
            "event_id": "pass-1",
            "seq": 1,
            "period": 1,
            "minute": 1,
            "second": 0,
            "type_id": 1,
            "team_id": "t1",
            "player_id": "p1",
            "x": 40.0,
            "y": 50.0,
            "qualifiers": [{"qualifierId": 2, "value": None}],
        }
    )
    assert event.shot_situation is None
    assert event.cross is True
    assert event.last_action is None
    assert event.is_home is None
