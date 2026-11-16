"""Final-third entry cells: one arrival per chain, credited with shot xG."""

from __future__ import annotations

from lpf.analytics.analysis.action_xt_chains import PossessionChain, ValuedAction
from lpf.analytics.analysis.final_third_entries import (
    DEEP_X,
    entries_for_side,
    pack_entries,
    zone_id_for,
)


def _action(
    *,
    kind: str = "pass",
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    outcome: str | None = "success",
) -> ValuedAction:
    return ValuedAction(
        event_id="event",
        seq=1,
        kind=kind,
        pass_type="simple" if kind == "pass" else "carry",
        player_id="player",
        x0=x0,
        y0=y0,
        x1=x1,
        y1=y1,
        score_state="drawing",
        shot_prob=0.0,
        xg_pred=0.0,
        threat=0.0,
        outcome=outcome,
    )


def _chain(
    team_id: str,
    actions: list[ValuedAction],
    *,
    shot_end: bool = False,
    goal_end: bool = False,
    shot_xg: float = 0.0,
) -> PossessionChain:
    return PossessionChain(
        chain_id=f"{team_id}-chain",
        match_id="match",
        torneo="apertura",
        team_id=team_id,
        home_team_id="central",
        away_team_id="rival",
        fecha=None,
        start_minute=1,
        start_period=1,
        shot_end=shot_end,
        goal_end=goal_end,
        shot_xg=shot_xg,
        actions=actions,
    )


def _pack(chains: list[PossessionChain], *, lado: str = "favor"):
    entries = entries_for_side(chains, equipo="central", lado=lado)  # type: ignore[arg-type]
    return pack_entries(
        entries,
        scope="match",
        lado=lado,  # type: ignore[arg-type]
        equipo="central",
        anio=2026,
        torneo="apertura",
        n_matches=1,
    )


def test_channel_entry_credits_shot_xg_once() -> None:
    chain = _chain(
        "central",
        [
            _action(x0=50, y0=10, x1=75, y1=10),
            _action(x0=75, y0=10, x1=60, y1=10),
            _action(x0=60, y0=30, x1=96, y1=30),
        ],
        shot_end=True,
        shot_xg=0.4,
    )
    result = _pack([chain])
    assert result["n_entries"] == 1
    bands = {zone["zone_id"]: zone for zone in result["zones"]}
    assert bands["near-0"]["count"] == 1
    assert bands["near-0"]["xg_sum"] == 0.4
    assert all(bands[f"deep-{index}"]["count"] == 0 for index in range(5))
    assert result["xg_sum"] == 0.4


def test_deep_half_keeps_the_wide_channels() -> None:
    wing = _chain(
        "central",
        [_action(x0=60, y0=5, x1=DEEP_X + 4.0, y1=5)],
        shot_end=True,
        shot_xg=0.05,
    )
    central = _chain(
        "central",
        [_action(x0=60, y0=34, x1=DEEP_X + 4.0, y1=34)],
        shot_end=True,
        shot_xg=0.2,
    )
    result = _pack([wing, central])
    zones = {zone["zone_id"]: zone for zone in result["zones"]}
    assert zones["deep-0"]["count"] == 1
    assert zones["deep-0"]["xg_sum"] == 0.05
    assert zones["deep-2"]["count"] == 1
    assert zones["deep-2"]["xg_sum"] == 0.2
    assert zone_id_for(DEEP_X - 1.0, 5.0) == "near-0"
    assert DEEP_X == 88.5
    assert zone_id_for(DEEP_X, 34.0) == "deep-2"


def test_pass_that_starts_inside_the_third_is_not_an_entry() -> None:
    chain = _chain("central", [_action(x0=75, y0=20, x1=90, y1=20)])
    result = _pack([chain])
    assert result["n_entries"] == 0


def test_failed_pass_is_not_an_entry() -> None:
    chain = _chain(
        "central",
        [_action(x0=50, y0=10, x1=80, y1=10, outcome="fail")],
    )
    result = _pack([chain])
    assert result["n_entries"] == 0


def test_carry_that_crosses_is_an_entry() -> None:
    chain = _chain(
        "central",
        [_action(kind="carry", x0=60, y0=40, x1=78, y1=40, outcome=None)],
        shot_end=True,
        goal_end=True,
        shot_xg=0.15,
    )
    result = _pack([chain])
    assert result["n_entries"] == 1
    assert result["n_goals"] == 1
    assert result["entries"][0]["goal"] is True


def test_contra_keeps_the_other_team() -> None:
    ours = _chain("central", [_action(x0=50, y0=10, x1=75, y1=10)], shot_xg=0.9, shot_end=True)
    theirs = _chain("rival", [_action(x0=40, y0=50, x1=80, y1=50)], shot_xg=0.1, shot_end=True)
    result = _pack([ours, theirs], lado="contra")
    assert result["n_entries"] == 1
    assert result["xg_sum"] == 0.1
