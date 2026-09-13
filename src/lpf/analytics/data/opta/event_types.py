"""Opta F24 type_id to canonical event type mapping."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# type_id -> (canonical_type_name, default_outcome)
#
# Codes follow the Opta F24 event-type definitions. Verified against the Liga
# Profesional Argentina feed: attempt events (13/14/15/16) cluster at high x
# (attacking third) while keeper and duel events cluster in defensive areas.
_EVENT_TYPE_REGISTRY: dict[int, tuple[str, str | None]] = {
    1: ("pass", None),
    2: ("offside_pass", "fail"),
    3: ("take_on", None),
    4: ("foul", None),
    5: ("out", None),
    6: ("corner_awarded", None),
    7: ("tackle", None),
    8: ("interception", None),
    9: ("turnover", "fail"),
    10: ("keeper_save", None),
    11: ("keeper_claim", None),
    12: ("clearance", None),
    13: ("shot", "miss"),
    14: ("shot", "post"),
    15: ("shot", "saved"),
    16: ("shot", "goal"),
    17: ("card", None),
    18: ("player_off", None),
    19: ("player_on", None),
    20: ("player_retired", None),
    21: ("player_returns", None),
    22: ("player_becomes_keeper", None),
    23: ("keeper_becomes_player", None),
    24: ("condition_change", None),
    25: ("official_change", None),
    27: ("start_delay", None),
    28: ("end_delay", None),
    30: ("period_end", None),
    32: ("period_start", None),
    34: ("team_setup", None),
    35: ("player_changed_position", None),
    36: ("player_changed_number", None),
    37: ("collection_end", None),
    38: ("temp_goal", "goal"),
    39: ("temp_shot", None),
    40: ("formation_change", None),
    41: ("keeper_punch", None),
    42: ("good_skill", None),
    43: ("deleted_event", None),
    44: ("aerial", None),
    45: ("challenge", "fail"),
    47: ("card_rescinded", None),
    49: ("ball_recovery", None),
    50: ("dispossessed", "fail"),
    51: ("error", "fail"),
    52: ("keeper_pickup", None),
    53: ("cross_not_claimed", None),
    54: ("keeper_smother", None),
    55: ("offside_provoked", None),
    56: ("shield_ball_out", None),
    57: ("foul_throw_in", "fail"),
    58: ("penalty_faced", None),
    59: ("keeper_sweeper", None),
    60: ("chance_missed", "miss"),
    61: ("ball_touch", None),
    63: ("temp_save", None),
    64: ("resume", None),
    65: ("contentious_decision", None),
    67: ("fifty_fifty", None),
    68: ("referee_drop_ball", None),
    69: ("failed_to_block", "fail"),
    70: ("injury_time_announcement", None),
    71: ("coach_setup", None),
    72: ("caught_offside", "fail"),
    73: ("other_ball_contact", None),
    74: ("blocked_pass", None),
    75: ("delayed_start", None),
    76: ("early_end", None),
    77: ("player_off_pitch", None),
    78: ("temp_card", None),
    79: ("coverage_interruption", None),
    80: ("drop_of_ball", None),
    81: ("obstacle", None),
    83: ("attempted_tackle", None),
    84: ("deleted_after_review", None),
}

# Attempt-on-goal event types. ``chance_missed`` (60) is a big chance that never
# became an attempt, so it is deliberately excluded.
SHOT_TYPE_IDS: frozenset[int] = frozenset({13, 14, 15, 16})

_WARNED_UNKNOWN: set[int] = set()


class EventTypeRegistry:
    """Maps Opta ``type_id`` integers to canonical event type names."""

    @staticmethod
    def lookup(type_id: int) -> tuple[str, str | None]:
        """
        Return ``(type_name, default_outcome)`` for an Opta ``type_id``.

        Unknown IDs return ``("unknown", None)`` and emit a warning once per ID.
        """
        if type_id in _EVENT_TYPE_REGISTRY:
            return _EVENT_TYPE_REGISTRY[type_id]

        if type_id not in _WARNED_UNKNOWN:
            logger.warning("Unknown Opta type_id=%s; mapping to type_name='unknown'", type_id)
            _WARNED_UNKNOWN.add(type_id)

        return "unknown", None

    @staticmethod
    def get_type_name(type_id: int) -> str:
        """Return the canonical type name for ``type_id``."""
        return EventTypeRegistry.lookup(type_id)[0]
