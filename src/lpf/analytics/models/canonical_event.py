"""Canonical internal event representation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CanonicalEvent:
    """
    Normalised event produced by the Opta translation layer.

    Analysis functions MUST consume only ``CanonicalEvent`` instances, never
    raw Opta ``type_id`` or ``qualifierId`` values.

    Coordinates ``x`` and ``y`` are in metres on a 105×68 pitch (0–105 × 0–68).
    ``located`` is False when the source omitted ``x`` or ``y`` (do not treat
    a converted origin as a real pitch location).
    ``involved_player_ids`` lists Opta player ids on lineup / setup events
    (empty on ordinary actions).
    ``card`` is ``yellow``, ``second_yellow``, or ``red`` on card events, else
    ``None``. A dismissal is ``second_yellow`` or ``red``.
    ``shot_situation`` is the attempt pattern (penalty, direct free kick,
    corner, set piece, fast break, or open play) and is set only on shots.
    ``foot`` is ``left`` or ``right`` when a foot qualifier is present;
    ``body_part`` stays ``head``, ``foot``, or ``other``.
    ``last_action`` and ``is_home`` are filled by match annotation, not by
    the translator.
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
    card: str | None = None
    shot_situation: str | None = None
    foot: str | None = None
    last_action: str | None = None
    is_home: bool | None = None
