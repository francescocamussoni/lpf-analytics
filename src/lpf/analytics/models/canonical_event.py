"""Canonical internal event representation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CanonicalEvent:
    """
    Normalised event produced by the Opta translation layer.

    Analysis functions MUST consume only ``CanonicalEvent`` instances, never
    raw Opta ``type_id`` or ``qualifierId`` values.

    Coordinates ``x`` and ``y`` are in StatsBomb pitch space (0–120 × 0–80).
    ``located`` is False when the source omitted ``x`` or ``y`` (do not treat
    a converted origin as a real pitch location).
    ``involved_player_ids`` lists Opta player ids on lineup / setup events
    (empty on ordinary actions).
    """

    event_id: str
    seq: int
    period: int
    minute: int
    second: int
    type_name: str
    raw_type_id: int
    outcome: str | None
    team_id: str
    player_id: str | None
    x: float
    y: float
    end_x: float | None
    end_y: float | None
    body_part: str | None
    fast_break: bool
    on_target: bool | None
    head_pass: bool
    from_set_piece: bool
    own_goal: bool = False
    blocked: bool = False
    is_penalty: bool = False
    located: bool = True
    involved_player_ids: tuple[str, ...] = ()
    assist: bool = False
    intentional_assist: bool = False
    cross: bool = False
    long_ball: bool = False
    through_ball: bool = False
    related_event_id: str | None = None
