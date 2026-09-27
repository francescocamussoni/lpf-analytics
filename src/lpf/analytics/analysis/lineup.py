"""Constant-lineup match segments from canonical events.

Adaptation Notes
----------------
Pantuso and Hvattum (2019) / Gelade and Hvattum (2020) split a match whenever
the on-pitch set changes. This module reconstructs that clock from
``team_setup`` plus ``player_on`` / ``player_off`` (canonical ``type_name``
only). A dismissal is a canonical ``card`` of ``second_yellow`` or ``red``;
the following segment records that count. ``11/|P|`` still comes from who is
on the pitch. Half-time does not invent a new XI. See ``docs/plus_minus.md``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from lpf.analytics.models.canonical_event import CanonicalEvent


@dataclass(frozen=True)
class MatchSegment:
    """Interval of constant on-pitch sets in one match."""

    match_id: str
    kickoff_date: str
    home_team_id: str
    away_team_id: str
    start_s: float
    end_s: float
    duration_min: float
    home_player_ids: tuple[str, ...]
    away_player_ids: tuple[str, ...]
    goal_diff: int
    g0: int
    g1: int
    weight: float
    home_dismissals: int = 0
    away_dismissals: int = 0


def abs_seconds(event: CanonicalEvent) -> float:
    """Absolute clock in seconds (same rule as the player-radar clock)."""
    t = float(event.minute * 60 + event.second)
    if event.period == 2 and event.minute < 45:
        t += 45.0 * 60.0
    return t


def _is_goal(event: CanonicalEvent) -> bool:
    if event.type_name != "shot":
        return False
    return bool(event.own_goal) or event.outcome in {"goal", "own_goal"}


def _home_goal_delta(event: CanonicalEvent, home_team_id: str, away_team_id: str) -> int:
    """+1 if the home side's score increases, -1 if the away side's does."""
    own = bool(event.own_goal) or event.outcome == "own_goal"
    if own:
        if event.team_id == home_team_id:
            return -1
        if event.team_id == away_team_id:
            return 1
        return 0
    if event.team_id == home_team_id:
        return 1
    if event.team_id == away_team_id:
        return -1
    return 0


_DISMISSAL_CARDS = frozenset({"second_yellow", "red"})


def _event_order(event: CanonicalEvent) -> tuple[float, int, int]:
    """Cards at a timestamp apply before the lineup change they cause."""
    kind = 0 if event.type_name == "card" else 1
    return (abs_seconds(event), kind, event.seq)


def _segment_weight(duration_min: float, g0: int, g1: int) -> float:
    from lpf.analytics.analysis.plus_minus_qp import segment_weight

    return segment_weight(duration_min, g0, g1)


def _match_end_s(events: list[CanonicalEvent]) -> float:
    end = 0.0
    for event in events:
        t = abs_seconds(event)
        if event.type_name == "period_end" and event.period == 2:
            return t
        if t > end:
            end = t
    return end


def segment_match(
    events: list[CanonicalEvent],
    *,
    match_id: str,
    kickoff_date: str,
    home_team_id: str,
    away_team_id: str,
) -> list[MatchSegment]:
    """Split ``events`` into constant-lineup segments. Empty if there is no XI."""
    ordered = sorted(events, key=_event_order)
    home: set[str] = set()
    away: set[str] = set()
    started = False
    seg_start: float | None = None
    running_g = 0
    seg_delta = 0
    home_reds = 0
    away_reds = 0
    open_home_reds = 0
    open_away_reds = 0
    segments: list[MatchSegment] = []

    def _begin(start_s: float) -> None:
        nonlocal seg_start, seg_delta, open_home_reds, open_away_reds
        seg_start = start_s
        seg_delta = 0
        open_home_reds = home_reds
        open_away_reds = away_reds

    def _close(end_s: float) -> None:
        nonlocal seg_start, seg_delta, running_g
        if not started or seg_start is None:
            return
        duration_min = (end_s - seg_start) / 60.0
        if duration_min <= 0:
            return
        g0 = running_g
        g1 = running_g + seg_delta
        segments.append(
            MatchSegment(
                match_id=match_id,
                kickoff_date=kickoff_date,
                home_team_id=home_team_id,
                away_team_id=away_team_id,
                start_s=seg_start,
                end_s=end_s,
                duration_min=duration_min,
                home_player_ids=tuple(sorted(home)),
                away_player_ids=tuple(sorted(away)),
                goal_diff=seg_delta,
                g0=g0,
                g1=g1,
                weight=_segment_weight(duration_min, g0, g1),
                home_dismissals=open_home_reds,
                away_dismissals=open_away_reds,
            )
        )
        running_g = g1
        seg_delta = 0
        seg_start = end_s

    for event in ordered:
        t = abs_seconds(event)
        if event.type_name == "card" and event.card in _DISMISSAL_CARDS:
            if event.team_id == home_team_id:
                home_reds += 1
            elif event.team_id == away_team_id:
                away_reds += 1
            continue
        if _is_goal(event) and started:
            seg_delta += _home_goal_delta(event, home_team_id, away_team_id)
            continue
        if event.type_name == "team_setup":
            ids = set(event.involved_player_ids)
            if event.team_id == home_team_id:
                home = ids
            elif event.team_id == away_team_id:
                away = ids
            if home and away and not started:
                started = True
                _begin(t)
            continue
        if event.type_name == "player_off" and event.player_id and started:
            _close(t)
            pid = event.player_id
            home.discard(pid)
            away.discard(pid)
            _begin(t)
            continue
        if event.type_name == "player_on" and event.player_id and started:
            _close(t)
            if event.team_id == home_team_id:
                home.add(event.player_id)
            elif event.team_id == away_team_id:
                away.add(event.player_id)
            _begin(t)
            continue

    if started:
        _close(_match_end_s(ordered))
    return segments


def player_minutes(segments: Iterable[MatchSegment]) -> dict[str, float]:
    """Sum segment duration for every player who appeared on pitch."""
    totals: dict[str, float] = {}
    for segment in segments:
        for player_id in (*segment.home_player_ids, *segment.away_player_ids):
            totals[player_id] = totals.get(player_id, 0.0) + segment.duration_min
    return totals


def appeared_player_ids(events: list[CanonicalEvent], team_id: str) -> set[str]:
    """Player ids on ``team_id`` in any positive-duration segment.

    Reuses :func:`segment_match`. A bench player who never enters a segment
    is absent. Does not apply the plus-minus 540-minute threshold.
    """
    ordered_teams: list[str] = []
    for event in events:
        if event.type_name == "team_setup" and event.team_id not in ordered_teams:
            ordered_teams.append(event.team_id)
    if team_id not in ordered_teams:
        ordered_teams.append(team_id)
    home_team_id = ordered_teams[0]
    away_team_id = ordered_teams[1] if len(ordered_teams) > 1 else ""
    segments = segment_match(
        events,
        match_id="",
        kickoff_date="",
        home_team_id=home_team_id,
        away_team_id=away_team_id,
    )
    appeared: set[str] = set()
    for segment in segments:
        if segment.duration_min <= 0:
            continue
        if team_id == segment.home_team_id:
            appeared.update(segment.home_player_ids)
        elif team_id == segment.away_team_id:
            appeared.update(segment.away_player_ids)
    return appeared


def minutes_from_events(
    events: list[CanonicalEvent],
    *,
    match_id: str,
    kickoff_date: str,
    home_team_id: str,
    away_team_id: str,
) -> Mapping[str, float]:
    """Minutes for one match (convenience wrapper around :func:`segment_match`)."""
    return player_minutes(
        segment_match(
            events,
            match_id=match_id,
            kickoff_date=kickoff_date,
            home_team_id=home_team_id,
            away_team_id=away_team_id,
        )
    )
