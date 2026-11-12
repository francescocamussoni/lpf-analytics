"""Opta F24 qualifierId to canonical attribute decoders."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from lpf.analytics.models.pitch import PITCH_LENGTH, PITCH_WIDTH

OPTA_MAX = 100.0
X_SCALE = PITCH_LENGTH / OPTA_MAX
Y_SCALE = PITCH_WIDTH / OPTA_MAX


def to_pitch_x(opta_x: float) -> float:
    """Scale an Opta x coordinate (0–100) to metres on a 105 m pitch."""
    return opta_x * X_SCALE


def to_pitch_y(opta_y: float) -> float:
    """
    Convert an Opta y coordinate (0–100) to metres on a 68 m pitch.

    Opta's origin sits at the bottom-left of the pitch. The canonical frame
    keeps the origin at the top-left, so the axis is flipped as well as rescaled.
    """
    return (OPTA_MAX - opta_y) * Y_SCALE


def _bool_flag(value: str | None) -> bool:
    if value is None:
        return True
    return value.strip() in {"1", "true", "True", "yes"}


def _str_value(value: str | None) -> str | None:
    return value


def _float_value(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _scale_x(value: str | None) -> float | None:
    if value is None:
        return None
    return to_pitch_x(float(value))


def _scale_y(value: str | None) -> float | None:
    if value is None:
        return None
    return to_pitch_y(float(value))


def _player_id_list(value: str | None) -> tuple[str, ...]:
    """Comma-separated Opta player ids (qualifier 30), order preserved, unique."""
    if value is None:
        return ()
    text = str(value).strip()
    if not text:
        return ()
    seen: set[str] = set()
    ordered: list[str] = []
    for part in text.replace(";", ",").split(","):
        player_id = part.strip()
        if not player_id or player_id in seen:
            continue
        seen.add(player_id)
        ordered.append(player_id)
    return tuple(ordered)


def _card_label(label: str) -> Callable[[str | None], str]:
    """Presence-only Opta card colour. Same ids as scraping quality checks."""

    def decode(value: str | None) -> str:
        del value
        return label

    return decode


def _int_list(value: str | None) -> tuple[int, ...]:
    """Comma-separated integers (qualifier 131 formation slots)."""
    if value is None:
        return ()
    text = str(value).strip()
    if not text:
        return ()
    slots: list[int] = []
    for part in text.replace(";", ",").split(","):
        token = part.strip()
        if not token:
            continue
        try:
            slots.append(int(float(token)))
        except ValueError:
            continue
    return tuple(slots)


# qualifierId -> (canonical_attr, decoder)
#
# Opta encodes most qualifiers as presence-only flags (``value`` is null), while
# coordinates and measurements carry a numeric string.
_QUALIFIER_DECODERS: dict[int, tuple[str, Callable[[str | None], Any]]] = {
    1: ("long_ball", _bool_flag),
    2: ("cross", _bool_flag),
    3: ("head_pass", _bool_flag),
    4: ("through_ball", _bool_flag),
    5: ("free_kick_taken", _bool_flag),
    6: ("corner_taken", _bool_flag),
    9: ("penalty", _bool_flag),
    14: ("last_line", _bool_flag),
    15: ("head", _bool_flag),
    20: ("right_foot", _bool_flag),
    21: ("other_body_part", _bool_flag),
    22: ("regular_play", _bool_flag),
    23: ("fast_break", _bool_flag),
    24: ("set_piece", _bool_flag),
    25: ("from_corner", _bool_flag),
    26: ("direct_free_kick", _bool_flag),
    28: ("own_goal", _bool_flag),
    29: ("assisted", _bool_flag),
    30: ("involved_player_ids", _player_id_list),
    # Card colour. Mirrors ``YELLOW_CARD_QUALIFIER_IDS`` / ``RED_CARD_QUALIFIER_IDS``
    # in ``lpf.scraping.normalize.quality`` (analytics must not import scraping).
    # 31 yellow, 32 second yellow (dismissal), 33–35 straight red (dismissal).
    31: ("card", _card_label("yellow")),
    32: ("card", _card_label("second_yellow")),
    33: ("card", _card_label("red")),
    34: ("card", _card_label("red")),
    35: ("card", _card_label("red")),
    55: ("related_event_id", _str_value),
    56: ("zone", _str_value),
    72: ("left_foot", _bool_flag),
    82: ("blocked", _bool_flag),
    102: ("goal_mouth_y", _float_value),
    103: ("goal_mouth_z", _float_value),
    107: ("throw_in", _bool_flag),
    130: ("formation", _str_value),
    131: ("formation_slots", _int_list),
    140: ("end_x", _scale_x),
    141: ("end_y", _scale_y),
    154: ("intentional_assist", _bool_flag),
    210: ("assist", _bool_flag),
    212: ("length", _float_value),
    213: ("angle", _float_value),
    215: ("individual_play", _bool_flag),
}


class QualifierMap:
    """Decodes Opta ``qualifierId`` values into canonical attribute names."""

    @staticmethod
    def decode(qualifier_id: int, value: str | None) -> tuple[str, Any] | None:
        """
        Decode a qualifier into ``(attr_name, decoded_value)``.

        Returns ``None`` if the qualifier ID is not mapped.
        """
        entry = _QUALIFIER_DECODERS.get(qualifier_id)
        if entry is None:
            return None
        attr_name, decoder = entry
        return attr_name, decoder(value)

    @staticmethod
    def known_ids() -> set[int]:
        """Return the set of mapped qualifier IDs."""
        return set(_QUALIFIER_DECODERS.keys())
