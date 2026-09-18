"""Danger-pass origins: completed open-play passes in the same possession.

Possession is derived from seq/period/team_id (no matplotlib, no events.json field).
"""

from __future__ import annotations

from lpf.analytics.analysis.heatmap_passes import is_heatmap_origin
from lpf.analytics.analysis.passes import PassAnalyzer
from lpf.analytics.analysis.shots import ShotAnalyzer
from lpf.analytics.models.canonical_event import CanonicalEvent

_WINDOW_SECONDS = 15
_RIVAL_BREAK_TYPES = frozenset({"pass", "shot"})


def _event_seconds(event: CanonicalEvent) -> int:
    return event.minute * 60 + event.second


def danger_pass_origins(
    events: list[CanonicalEvent],
    club_id: str,
) -> list[CanonicalEvent]:
    """Return each danger pass of ``club_id`` once (next shot in a 0–15 s window)."""
    shots = [
        event
        for event in ShotAnalyzer._select_shots(events)
        if event.team_id == club_id
    ]
    candidates = [
        event
        for event in events
        if is_heatmap_origin(event, club_id) and PassAnalyzer._is_completed(event)
    ]
    rival_breaks = [
        event
        for event in events
        if event.team_id != club_id and event.type_name in _RIVAL_BREAK_TYPES
    ]
    selected: list[CanonicalEvent] = []
    for pass_event in candidates:
        best: tuple[int, int] | None = None
        t_pass = _event_seconds(pass_event)
        for shot in shots:
            if shot.period != pass_event.period:
                continue
            if pass_event.seq >= shot.seq:
                continue
            delta = _event_seconds(shot) - t_pass
            if delta < 0 or delta > _WINDOW_SECONDS:
                continue
            interrupted = any(
                event.period == pass_event.period
                and pass_event.seq < event.seq < shot.seq
                for event in rival_breaks
            )
            if interrupted:
                continue
            key = (delta, shot.seq)
            if best is None or key < best:
                best = key
        if best is not None:
            selected.append(pass_event)
    return selected
