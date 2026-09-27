"""Unit tests for constant-lineup match segments (T004)."""

from __future__ import annotations

import pytest

from lpf.analytics.models.canonical_event import CanonicalEvent

HOME = "team-pm-home"
AWAY = "team-pm-away"
HOME_XI = tuple(f"pm-h{i:02d}" for i in range(1, 12))
AWAY_XI = tuple(f"pm-a{i:02d}" for i in range(1, 12))


def _event(
    *,
    seq: int,
    type_name: str,
    minute: int,
    period: int = 1,
    team_id: str = HOME,
    player_id: str | None = None,
    outcome: str | None = None,
    own_goal: bool = False,
    involved: tuple[str, ...] = (),
    second: int = 0,
    raw_type_id: int = 1,
    card: str | None = None,
) -> CanonicalEvent:
    return CanonicalEvent(
        event_id=f"e{seq}",
        seq=seq,
        period=period,
        minute=minute,
        second=second,
        type_name=type_name,
        raw_type_id=raw_type_id,
        outcome=outcome,
        team_id=team_id,
        player_id=player_id,
        x=0.0,
        y=0.0,
        end_x=None,
        end_y=None,
        body_part=None,
        fast_break=False,
        on_target=None,
        head_pass=False,
        from_set_piece=False,
        own_goal=own_goal,
        involved_player_ids=involved,
        card=card,
    )


def _setup_pair(seq_start: int = 0) -> list[CanonicalEvent]:
    return [
        _event(
            seq=seq_start,
            type_name="team_setup",
            minute=0,
            period=16,
            team_id=HOME,
            involved=HOME_XI,
            raw_type_id=34,
        ),
        _event(
            seq=seq_start + 1,
            type_name="team_setup",
            minute=0,
            period=16,
            team_id=AWAY,
            involved=AWAY_XI,
            raw_type_id=34,
        ),
    ]


def _full_90_bookends(seq_start: int = 2) -> list[CanonicalEvent]:
    return [
        _event(seq=seq_start, type_name="period_start", minute=0, period=1, raw_type_id=32),
        _event(seq=seq_start + 1, type_name="period_end", minute=45, period=1, raw_type_id=30),
        _event(seq=seq_start + 2, type_name="period_start", minute=45, period=2, raw_type_id=32),
        _event(seq=seq_start + 3, type_name="period_end", minute=90, period=2, raw_type_id=30),
    ]


def test_new_segment_on_substitution():
    from lpf.analytics.analysis.lineup import segment_match

    events = [
        *_setup_pair(),
        _event(seq=2, type_name="period_start", minute=0, period=1, raw_type_id=32),
        _event(seq=3, type_name="period_end", minute=45, period=1, raw_type_id=30),
        _event(seq=4, type_name="period_start", minute=45, period=2, raw_type_id=32),
        _event(
            seq=5,
            type_name="player_off",
            minute=60,
            period=2,
            player_id="pm-h11",
            raw_type_id=18,
        ),
        _event(
            seq=6,
            type_name="player_on",
            minute=60,
            period=2,
            player_id="pm-h12",
            raw_type_id=19,
        ),
        _event(seq=7, type_name="period_end", minute=90, period=2, raw_type_id=30),
    ]
    segments = segment_match(
        events,
        match_id="m1",
        kickoff_date="2026-04-01",
        home_team_id=HOME,
        away_team_id=AWAY,
    )
    assert len(segments) == 2
    assert "pm-h11" in segments[0].home_player_ids
    assert "pm-h12" not in segments[0].home_player_ids
    assert "pm-h12" in segments[1].home_player_ids
    assert "pm-h11" not in segments[1].home_player_ids
    assert segments[0].duration_min == pytest.approx(60.0)
    assert segments[1].duration_min == pytest.approx(30.0)


def test_period_break_does_not_invent_a_new_xi():
    from lpf.analytics.analysis.lineup import segment_match

    events = [*_setup_pair(), *_full_90_bookends()]
    segments = segment_match(
        events,
        match_id="m0",
        kickoff_date="2026-04-08",
        home_team_id=HOME,
        away_team_id=AWAY,
    )
    assert len(segments) == 1
    assert segments[0].home_player_ids == HOME_XI
    assert segments[0].away_player_ids == AWAY_XI
    assert segments[0].duration_min == pytest.approx(90.0)
    assert segments[0].goal_diff == 0


def test_zero_zero_still_yields_segments():
    from lpf.analytics.analysis.lineup import segment_match

    events = [*_setup_pair(), *_full_90_bookends()]
    segments = segment_match(
        events,
        match_id="m0",
        kickoff_date="2026-04-08",
        home_team_id=HOME,
        away_team_id=AWAY,
    )
    assert segments
    assert all(seg.goal_diff == 0 for seg in segments)


def test_own_goal_moves_home_goal_difference():
    from lpf.analytics.analysis.lineup import segment_match

    events = [
        *_setup_pair(),
        _event(seq=2, type_name="period_start", minute=0, period=1, raw_type_id=32),
        _event(
            seq=3,
            type_name="shot",
            minute=10,
            period=1,
            team_id=HOME,
            player_id="pm-h09",
            outcome="own_goal",
            own_goal=True,
            raw_type_id=16,
        ),
        _event(seq=4, type_name="period_end", minute=45, period=1, raw_type_id=30),
        _event(seq=5, type_name="period_start", minute=45, period=2, raw_type_id=32),
        _event(seq=6, type_name="period_end", minute=90, period=2, raw_type_id=30),
    ]
    segments = segment_match(
        events,
        match_id="m-og",
        kickoff_date="2026-04-01",
        home_team_id=HOME,
        away_team_id=AWAY,
    )
    assert sum(seg.goal_diff for seg in segments) == -1
    assert segments[0].g0 == 0
    assert segments[0].g1 == -1


def test_dismissal_is_counted_on_the_following_segment():
    from lpf.analytics.analysis.lineup import segment_match

    events = [
        *_setup_pair(),
        *_full_90_bookends(),
        _event(
            seq=8,
            type_name="card",
            minute=30,
            period=1,
            player_id="pm-h11",
            raw_type_id=17,
            card="red",
        ),
        _event(
            seq=9,
            type_name="player_off",
            minute=30,
            period=1,
            player_id="pm-h11",
            raw_type_id=18,
        ),
    ]
    segments = segment_match(
        events,
        match_id="m-red",
        kickoff_date="2026-04-01",
        home_team_id=HOME,
        away_team_id=AWAY,
    )
    assert len(segments) == 2
    assert segments[0].home_dismissals == 0
    assert segments[1].home_dismissals == 1
    assert segments[1].away_dismissals == 0
    assert "pm-h11" not in segments[1].home_player_ids


def test_no_xi_skips_match():
    from lpf.analytics.analysis.lineup import segment_match

    events = [
        _event(seq=0, type_name="period_start", minute=0, period=1, raw_type_id=32),
        _event(seq=1, type_name="period_end", minute=90, period=2, raw_type_id=30),
    ]
    segments = segment_match(
        events,
        match_id="empty",
        kickoff_date="2026-04-01",
        home_team_id=HOME,
        away_team_id=AWAY,
    )
    assert segments == []
