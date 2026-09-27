"""On-pitch appearance uses lineup segments, not minutes thresholds."""

from __future__ import annotations

from lpf.analytics.analysis.lineup import appeared_player_ids
from lpf.analytics.models.canonical_event import CanonicalEvent

HOME = "t-home"
AWAY = "t-away"
HOME_XI = tuple(f"xt-h{i:02d}" for i in range(1, 12))
AWAY_XI = tuple(f"xt-a{i:02d}" for i in range(1, 12))


def _event(**overrides: object) -> CanonicalEvent:
    payload: dict[str, object] = {
        "event_id": "e",
        "seq": 0,
        "period": 1,
        "minute": 0,
        "second": 0,
        "type_name": "team_setup",
        "raw_type_id": 34,
        "outcome": None,
        "team_id": HOME,
        "player_id": None,
        "x": 0.0,
        "y": 0.0,
        "end_x": None,
        "end_y": None,
        "body_part": None,
        "fast_break": False,
        "on_target": None,
        "head_pass": False,
        "from_set_piece": False,
        "involved_player_ids": (),
    }
    payload.update(overrides)
    return CanonicalEvent(**payload)  # type: ignore[arg-type]


def _match() -> list[CanonicalEvent]:
    return [
        _event(event_id="h", seq=0, period=16, involved_player_ids=HOME_XI),
        _event(
            event_id="a",
            seq=1,
            period=16,
            team_id=AWAY,
            involved_player_ids=AWAY_XI,
        ),
        _event(event_id="end", seq=2, type_name="period_end", period=2, minute=90, raw_type_id=30),
    ]


def test_starter_appears_and_bench_does_not() -> None:
    events = _match()
    on_pitch = appeared_player_ids(events, HOME)
    assert "xt-h01" in on_pitch
    assert "xt-h12" not in on_pitch
    assert "xt-a01" not in on_pitch
    assert "xt-a01" in appeared_player_ids(events, AWAY)
