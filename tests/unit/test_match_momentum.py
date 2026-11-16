"""Match momentum from fixed events. Does not read the data root."""

from __future__ import annotations

import pytest

from lpf.analytics.analysis.match_momentum import (
    action_situations,
    analyze_match_momentum,
    momentum_result,
    position_situations,
)
from lpf.analytics.analysis.action_xt_chains import PossessionChain, ValuedAction
from lpf.analytics.models.canonical_event import CanonicalEvent
from lpf.analytics.models.xt import N_ZONES, ThreatSurface, zone_index
from lpf.core.coverage import CoverageSummary


def _event(**overrides: object) -> CanonicalEvent:
    fields: dict[str, object] = {
        "event_id": "e",
        "seq": 1,
        "period": 1,
        "minute": 10,
        "second": 0,
        "type_name": "pass",
        "raw_type_id": 1,
        "outcome": "success",
        "team_id": "home",
        "player_id": "p1",
        "x": 20.0,
        "y": 34.0,
        "end_x": 30.0,
        "end_y": 34.0,
        "body_part": None,
        "fast_break": False,
        "on_target": None,
        "head_pass": False,
        "from_set_piece": False,
        "located": True,
    }
    fields.update(overrides)
    return CanonicalEvent(**fields)  # type: ignore[arg-type]


def _surface(values: dict[int, float]) -> ThreatSurface:
    xt = [0.0] * N_ZONES
    for index, value in values.items():
        xt[index] = value
    zeros = tuple(0.0 for _ in range(N_ZONES))
    counts = tuple(0 for _ in range(N_ZONES))
    row = tuple(0.0 for _ in range(N_ZONES))
    return ThreatSurface(
        xt=tuple(xt),
        move_probability=zeros,
        shot_probability=zeros,
        goal_probability=zeros,
        transition=tuple(row for _ in range(N_ZONES)),
        move_count=counts,
        shot_count=counts,
        goal_count=counts,
        n_matches=1,
        match_ids=("m",),
        n_excluded=0,
        coverage=CoverageSummary(complete=1, partial=0, missing=0, unknown=0, total=1),
    )


def _result(events: list[CanonicalEvent], situations: list[tuple[int, int, str, float]]) -> dict:
    return momentum_result(
        events,
        situations,
        home_id="home",
        away_id="away",
        home_slug="home-fc",
        away_slug="away-fc",
        source="position",
        anio=2026,
        torneo="clausura",
        fecha="fecha-01",
    )


def test_minute_keeps_the_larger_situation() -> None:
    low = zone_index(10.0, 34.0)
    high = zone_index(40.0, 34.0)
    assert low is not None and high is not None and low != high
    events = [
        _event(event_id="a", seq=1, x=10, y=34, end_x=12, end_y=34, minute=12),
        _event(event_id="b", seq=2, x=40, y=34, end_x=42, end_y=34, minute=12),
    ]
    surface = _surface({low: 0.02, high: 0.08})
    situations = position_situations(events, surface, {})
    result = _result(events, situations)
    period = result["periods"][0]
    index = period["minutes"].index(12)
    assert period["difference"][index] == pytest.approx(0.08)


def test_shot_xg_above_the_cap_becomes_one_tenth() -> None:
    events = [
        _event(
            event_id="shot",
            seq=1,
            type_name="shot",
            outcome="miss",
            shot_situation="open_play",
            end_x=None,
            end_y=None,
            x=90,
            y=34,
            minute=20,
        )
    ]
    situations = position_situations(events, _surface({}), {"shot": 0.4})
    result = _result(events, situations)
    period = result["periods"][0]
    assert period["difference"][period["minutes"].index(20)] == pytest.approx(0.1)


def test_a_gap_minute_is_zero() -> None:
    zone = zone_index(40.0, 34.0)
    assert zone is not None
    events = [
        _event(event_id="a", seq=1, minute=8, x=40, y=34, end_x=42, end_y=34),
        _event(event_id="b", seq=2, minute=10, x=40, y=34, end_x=42, end_y=34),
    ]
    situations = position_situations(events, _surface({zone: 0.05}), {})
    period = _result(events, situations)["periods"][0]
    assert period["minutes"] == [8, 9, 10]
    assert period["difference"][1] == 0.0


def test_second_half_does_not_keep_the_first_peak() -> None:
    events = [
        _event(
            event_id="shot",
            seq=1,
            type_name="shot",
            outcome="miss",
            shot_situation="open_play",
            end_x=None,
            end_y=None,
            minute=44,
        ),
        _event(event_id="quiet", seq=2, period=2, minute=46, x=10, y=34, end_x=12, end_y=34),
    ]
    situations = position_situations(events, _surface({}), {"shot": 0.4})
    result = _result(events, situations)
    second = result["periods"][1]
    assert second["minutes"][0] == 46
    assert second["difference"][0] == 0.0
    assert result["periods"][0]["difference"][-1] == pytest.approx(0.1)


def test_short_carry_is_dropped_and_five_metres_count() -> None:
    pass_zone = zone_index(30.0, 34.0)
    carry_zone = zone_index(35.0, 34.0)
    assert pass_zone is not None and carry_zone is not None and pass_zone != carry_zone
    surface = _surface({pass_zone: 0.0, carry_zone: 0.2})

    def carry(distance_x: float, tag: str) -> list[CanonicalEvent]:
        return [
            _event(
                event_id=f"pass-{tag}",
                seq=1,
                player_id="passer",
                x=20,
                y=34,
                end_x=30,
                end_y=34,
                minute=15,
            ),
            _event(
                event_id=f"next-{tag}",
                seq=2,
                type_name="take_on",
                player_id="carrier",
                x=30 + distance_x,
                y=34,
                end_x=None,
                end_y=None,
                minute=15,
            ),
        ]

    short = position_situations(carry(4.0, "short"), surface, {})
    long = position_situations(carry(5.0, "long"), surface, {})
    assert _result(carry(4.0, "short"), short)["periods"][0]["difference"] == [0.0]
    long_period = _result(carry(5.0, "long"), long)["periods"][0]
    assert long_period["difference"] == [pytest.approx(0.1)]


def test_action_carry_uses_the_same_five_metre_cut() -> None:
    def chain(distance: float) -> PossessionChain:
        return PossessionChain(
            chain_id="c",
            match_id="m",
            torneo="clausura",
            team_id="home",
            home_team_id="home",
            away_team_id="away",
            fecha="fecha-01",
            start_minute=10,
            start_period=1,
            shot_end=False,
            goal_end=False,
            shot_xg=0.0,
            actions=[
                ValuedAction(
                    event_id="carry",
                    seq=1,
                    kind="carry",
                    pass_type="carry",
                    player_id="p",
                    x0=10,
                    y0=34,
                    x1=10 + distance,
                    y1=34,
                    score_state="drawing",
                    shot_prob=1,
                    xg_pred=0.2,
                    threat=0.2,
                    minute=10,
                )
            ],
        )

    assert action_situations([chain(4.9)]) == []
    kept = action_situations([chain(5.0)])
    assert kept == [(1, 10, "home", 0.2)]


def test_set_piece_shot_does_not_enter_the_maximum() -> None:
    events = [
        _event(
            event_id="pen",
            seq=1,
            type_name="shot",
            outcome="goal",
            shot_situation="penalty",
            from_set_piece=True,
            is_penalty=True,
            end_x=None,
            end_y=None,
            minute=30,
        )
    ]
    situations = position_situations(events, _surface({}), {"pen": 0.76})
    result = _result(events, situations)
    period = result["periods"][0]
    assert period["difference"][period["minutes"].index(30)] == 0.0
    assert result["score"] == {"home": 1, "away": 0}
    assert result["goals"][0]["team"] == "home-fc"


def test_own_goal_is_marked_for_the_other_team_and_adds_no_value() -> None:
    events = [
        _event(
            event_id="og",
            seq=1,
            type_name="shot",
            outcome="own_goal",
            own_goal=True,
            shot_situation="open_play",
            end_x=None,
            end_y=None,
            minute=33,
            team_id="home",
        )
    ]
    situations = position_situations(events, _surface({}), {"og": 0.5})
    result = _result(events, situations)
    assert situations == []
    assert result["score"] == {"home": 0, "away": 1}
    assert result["goals"] == [{"period": 1, "minute": 33, "team": "away-fc"}]


def test_smooth_is_a_gaussian_of_sigma_one() -> None:
    from scipy.ndimage import gaussian_filter1d

    from lpf.analytics.viz.match_momentum import smooth_difference

    raw = [0.12, 0.0, 0.04, 0.0, 0.0, 0.08]
    assert smooth_difference(raw) == pytest.approx(gaussian_filter1d(raw, sigma=1))
    assert smooth_difference([]) == []


def test_source_must_be_position_or_action() -> None:
    with pytest.raises(ValueError, match="source"):
        analyze_match_momentum(
            anio=2026,
            torneo="clausura",
            equipo="home-fc",
            rival="away-fc",
            fecha="fecha-01",
            source="net",
        )
